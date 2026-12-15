import innovation_runtime as runtime
SPEC={'mode': 'aid', 'activity': 'aid', 'hours': 2, 'cents': 0, 'transfer': 100, 'cross': True}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
