import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'learn', 'kind': 'publication', 'hours': 12, 'cents': 40, 'target': 'work', 'sell': True}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
