import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'learn', 'kind': 'publication', 'hours': 9, 'cents': 25, 'target': 'work'}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
