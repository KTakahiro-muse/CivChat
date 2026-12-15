import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'publication', 'kind': 'publication', 'hours': 6, 'cents': 15, 'cross': True}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
