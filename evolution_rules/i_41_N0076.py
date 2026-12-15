import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'trade', 'kind': 'publication', 'hours': 12, 'cents': 35, 'target': 'trade'}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
