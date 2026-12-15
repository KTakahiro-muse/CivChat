import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'learn', 'kind': 'publication', 'hours': 14, 'cents': 40, 'target': 'trade'}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
