import innovation_runtime as runtime
SPEC={'mode': 'habit', 'activity': 'work', 'hours': 5, 'cents': 5, 'change': 0.012}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
