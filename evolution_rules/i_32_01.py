import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'publication', 'kind': 'publication', 'hours': 16, 'cents': 50, 'cross': True, 'target': 'research'}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
