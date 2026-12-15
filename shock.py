import copy
import engine as e

def compare(seed=40002,actors=1000):
    w=e.init(seed,actors)
    p,_=e.step(w)
    records={}
    for label in ['control','shortage']:
        v=copy.deepcopy(w);phy=copy.deepcopy(p)
        rows=[]
        for n in range(1,13):
            v['supply_factors']={'ネルヴァ':{'fuel':.5}} if label=='shortage' and n<=4 else {}
            phy,_=e.step(v,phy)
            e.audit(v,phy)
            m=v['markets']['ネルヴァ']
            rows.append(dict(period=n+1,**{k:x['price'] for k,x in m['industries'].items()},
                            basket=m['basket'],cost=v['regions']['ネルヴァ']['cost_index'],income=m['earnings']))
        records[label]=rows
    return records

if __name__=='__main__':
    data=compare()
    e.save('shock.json',data)
    for a,b in zip(data['control'],data['shortage']):
        print(a['period'],*[round(100*(b[k]/a[k]-1),3) for k in ('fuel','transport','food','cost','income')])
