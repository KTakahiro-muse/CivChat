import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'trade', 'kind': 'publication', 'hours': 8, 'cents': 20, 'sell': True}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
