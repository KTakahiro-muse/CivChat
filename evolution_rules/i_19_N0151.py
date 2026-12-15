import innovation_runtime as runtime
SPEC={'mode': 'contract', 'activity': 'trade', 'hours': 6, 'cents': 30}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
