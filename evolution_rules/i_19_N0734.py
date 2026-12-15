import innovation_runtime as runtime
SPEC={'mode': 'tool', 'activity': 'work', 'hours': 10, 'cents': 25, 'sell': True}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
