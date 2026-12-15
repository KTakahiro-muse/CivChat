import innovation_runtime as runtime
SPEC={'mode': 'ritual', 'activity': 'social', 'hours': 1, 'cents': 0, 'cross': True}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
