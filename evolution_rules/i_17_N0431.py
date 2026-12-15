import innovation_runtime as runtime
SPEC={'mode': 'aid', 'activity': 'care', 'hours': 4, 'cents': 0, 'transfer': 60, 'cross': True}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
