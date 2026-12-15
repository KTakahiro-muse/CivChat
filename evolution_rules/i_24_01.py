import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'publication', 'kind': 'publication', 'hours': 20, 'cents': 80, 'cross': True, 'sell': True}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
