"""Reusable obligations; settlement never invents money or changes past sales."""
import econ_base
import econ_records
import world_laws
_SETTLE_CHOICES=('currency','medium','in_kind','labor')
def _denomination_choice(w,kind,denomination,subject):
    """Validate an N3 settlement-denomination choice at issue time.

    Returns None when no (non-default) denomination is to be stored on
    the ledger row -- the row then keeps exactly its current shape --
    or a (denomination, subject) pair to store. A choice is only
    available while the generalized substrate (econ_base) is enabled,
    and loans are not generalizable: they stay settled in kind.
    """
    if denomination is None and subject is None:return None
    if not econ_base.enabled(w):raise ValueError('settlement denomination requires the econ base')
    if kind=='loan':raise ValueError('loans settle in kind; denomination is not a choice')
    if denomination is None:raise ValueError('a settlement subject needs a denomination')
    if denomination not in _SETTLE_CHOICES:raise ValueError('unknown settlement denomination')
    if denomination=='in_kind':
        if not isinstance(subject,dict) or set(subject)!={'object','units'}:raise ValueError('in_kind subject is {object, units}')
        if subject['object'] not in w.get('objects',{}):raise ValueError('in_kind subject object does not exist')
        if type(subject['units']) is not int or subject['units']<1:raise ValueError('in_kind subject units must be a positive int')
    elif denomination=='labor':
        if not isinstance(subject,dict) or set(subject)!={'hours','action'}:raise ValueError('labor subject is {hours, action}')
        if isinstance(subject['hours'],bool) or not isinstance(subject['hours'],(int,float)) or subject['hours']<=0:raise ValueError('labor subject hours must be positive')
        if not isinstance(subject['action'],str) or not subject['action']:raise ValueError('labor subject action must be a non-empty string')
    elif subject is not None:raise ValueError('currency/medium denominations take no subject')
    if denomination==econ_base.default_denomination(kind):return None
    return denomination,dict(subject) if isinstance(subject,dict) else subject
def issue(w,api,lender,borrower,oid,kind,term=1,denomination=None,subject=None):
    choice=_denomination_choice(w,kind,denomination,subject)
    if term<1 or term>40 or lender==borrower:return False
    o=w['objects'][oid];a,b=w['actors'][lender],w['actors'][borrower]
    if not api.live(a) or not api.live(b) or a['location']!=b['location'] or o['owner']!=lender or o['units']<1:return False
    if w['ties'].get(borrower+':'+lender,{}).get('trust',0)<.45:return False
    ledger=w.setdefault('contracts',{})
    if any(x['borrower']==borrower and x['object']==oid and x['status']=='open' for x in ledger.values()):return False
    if kind=='loan' and o['kind']!='equipment':return False
    if kind not in ('loan','credit_sale'):raise ValueError('unknown contract')
    if kind=='credit_sale' and o['price']<=0:return False
    if not world_laws.credit_allows(w,api,lender,borrower,term,kind):return False
    cid='C'+str(len(ledger)+1)
    o['units']-=1
    if oid not in b['known_objects']:b['known_objects'].append(oid)
    if kind=='credit_sale':
        inv=b.setdefault('inventory',{});inv[oid]=inv.get(oid,0)+1
    else:
        inv=b.setdefault('borrowed_equipment',{});inv[oid]=inv.get(oid,0)+1
    ledger[cid]=dict(id=cid,kind=kind,lender=lender,borrower=borrower,object=oid,due=w['period']+1+term,amount=o['price'] if kind=='credit_sale' else 0,status='open')
    if choice is not None:ledger[cid]['denomination'],ledger[cid]['subject']=choice
    issued=api.log(w,'contract_issued',actor=lender,peer=borrower,contract=cid,category=kind,object=oid,due=ledger[cid]['due'])
    if econ_records.enabled(w):econ_records.record_issue(w,ledger[cid],issued)
    return True

def cash_loan(w,api,lender,borrower,cents,term=3,denomination=None,subject=None):
    choice=_denomination_choice(w,'cash_loan',denomination,subject)
    if type(cents) is not int or cents<=0 or not 1<=term<=40 or lender==borrower:return False
    a,b=w['actors'][lender],w['actors'][borrower]
    if not api.live(a) or not api.live(b) or a['location']!=b['location']:return False
    if w['ties'].get(borrower+':'+lender,{}).get('trust',0)<.60:return False
    ledger=w.setdefault('contracts',{})
    if any(x['borrower']==borrower and x['kind']=='cash_loan' and x['status']=='open' for x in ledger.values()):return False
    if not world_laws.credit_allows(w,api,lender,borrower,term,'cash_loan'):return False
    if not api.pay(w,lender,borrower,cents,'現金信用貸出'):return False
    cid='C'+str(len(ledger)+1)
    ledger[cid]=dict(id=cid,kind='cash_loan',lender=lender,borrower=borrower,object=None,due=w['period']+1+term,amount=cents,status='open')
    if choice is not None:ledger[cid]['denomination'],ledger[cid]['subject']=choice
    issued=api.log(w,'contract_issued',actor=lender,peer=borrower,contract=cid,category='cash_loan',cents=cents,due=ledger[cid]['due'])
    if econ_records.enabled(w):econ_records.record_issue(w,ledger[cid],issued)
    return True

def assign(w,api,lender,new_lender,cid):
    """Transfer the creditor side of an open obligation to a third party.

    The debtor, the object, the amount, the denomination and the due
    period are unchanged; only who is owed changes. This is the
    substrate under the N7 effect vocabulary's claim assignment: a
    claim that can change hands can itself be used to pay a third
    party, which is the form an observer may later classify as credit
    money. No new credit is created, so world_laws.credit_allows does
    not apply, and nothing moves at assignment time.
    """
    ledger=w.get('contracts',{})
    row=ledger.get(cid)
    if not row or row['status']!='open' or row['lender']!=lender:return False
    if new_lender==lender or new_lender==row['borrower']:return False
    a,b=w['actors'].get(lender),w['actors'].get(new_lender)
    if a is None or b is None or not api.live(a) or not api.live(b) or a['location']!=b['location']:return False
    row['lender']=new_lender
    oid=row['object']
    if oid is not None and oid not in b['known_objects']:b['known_objects'].append(oid)
    assigned=api.log(w,'contract_assigned',actor=lender,peer=new_lender,contract=cid,category=row['kind'])
    if econ_records.enabled(w):econ_records.record_assign(w,cid,lender,new_lender,assigned)
    return True

def _settle_alt(w,api,row,recipient,alive,denomination):
    """Settle in kind or in labour through the generalized substrate.

    Returns True when what the denomination names actually moved from
    the debtor to `recipient`. Nothing is invented on failure: the
    caller marks the row defaulted, exactly as on a failed payment.
    """
    subject=row.get('subject') or {}
    if not alive or recipient==row['borrower']:return False
    if denomination=='in_kind':
        return econ_base.transfer_inventory(w,row['borrower'],recipient,subject['object'],subject['units'])
    return econ_base.transfer(w,api,row['borrower'],recipient,econ_base.time_item(subject['hours']),'労働による決済')
def _alt_leg(b,recipient,row,denomination):
    subject=row.get('subject') or {}
    if denomination=='in_kind':
        return econ_records.leg(b,recipient,econ_records.object_item(subject['object'],subject['units']))
    return econ_records.leg(b,recipient,econ_base.time_item(subject['hours']))
def settle(w,api):
    for cid,row in w.get('contracts',{}).items():
        if row['status']!='open':continue
        a,b=row['lender'],row['borrower'];oid=row['object']
        debtor=w['actors'][b];alive=api.live(debtor)
        if row['due']>w['period']+1 and alive:continue
        denomination=row.get('denomination') or econ_base.default_denomination(row['kind'])
        if row['kind']=='cash_loan':
            if denomination in ('in_kind','labor'):
                ok=_settle_alt(w,api,row,a,alive,denomination)
                row['status']='paid' if ok else 'defaulted'
                if not ok and alive:
                    t=api.relation(w,a,b);t['trust']=api.clamp(t['trust']-.15);t['conflict']=api.clamp(t['conflict']+.1)
                row['settled_period']=w['period']+1
                settled=api.log(w,'contract_'+row['status'],actor=a,peer=b,contract=cid,category='cash_loan',cents=row['amount'])
                if econ_records.enabled(w):
                    moved=[_alt_leg(b,a,row,denomination)] if ok else []
                    econ_records.record_settle(w,row,settled,moved)
                continue
            ok=alive and api.pay(w,b,a,row['amount'],'現金信用返済')
            row['status']='paid' if ok else 'defaulted'
            if not ok and alive:
                t=api.relation(w,a,b);t['trust']=api.clamp(t['trust']-.15);t['conflict']=api.clamp(t['conflict']+.1)
            row['settled_period']=w['period']+1
            settled=api.log(w,'contract_'+row['status'],actor=a,peer=b,contract=cid,category='cash_loan',cents=row['amount'])
            if econ_records.enabled(w):
                moved=[econ_records.leg(b,a,econ_records.currency_item(row['amount']))] if ok else []
                econ_records.record_settle(w,row,settled,moved)
            continue
        o=w['objects'][oid]
        if row['kind']=='loan':
            inv=debtor.setdefault('borrowed_equipment',{})
            ok=inv.get(oid,0)>0
            if ok:inv[oid]-=1;o['units']+=1
            row['status']='returned' if ok else 'damaged'
        else:
            recipient=o['owner'] if not api.live(w['actors'][a]) else a
            if denomination in ('in_kind','labor'):
                ok=_settle_alt(w,api,row,recipient,alive,denomination)
            else:
                ok=alive and recipient!=b and api.pay(w,b,recipient,row['amount'],'後払い決済')
            row['status']='paid' if ok else 'defaulted'
            if not ok and alive:
                t=api.relation(w,a,b);t['trust']=api.clamp(t['trust']-.15);t['conflict']=api.clamp(t['conflict']+.1)
        row['settled_period']=w['period']+1
        settled=api.log(w,'contract_'+row['status'],actor=a,peer=b,contract=cid,object=oid)
        if econ_records.enabled(w):
            if row['kind']=='loan':
                moved=[econ_records.leg(b,a,econ_records.object_item(oid,1))] if ok else []
            elif denomination in ('in_kind','labor'):
                moved=[_alt_leg(b,recipient,row,denomination)] if ok else []
            else:
                moved=[econ_records.leg(b,recipient,econ_records.currency_item(row['amount']))] if ok else []
            econ_records.record_settle(w,row,settled,moved)
