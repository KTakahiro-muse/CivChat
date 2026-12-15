import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'learn', 'hours': 9, 'cents': 25, 'target': 'learn'}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
