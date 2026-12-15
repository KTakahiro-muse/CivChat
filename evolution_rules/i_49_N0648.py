import innovation_runtime as runtime
SPEC={'mode': 'trial', 'activity': 'work', 'hours': 6, 'cents': 10}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
