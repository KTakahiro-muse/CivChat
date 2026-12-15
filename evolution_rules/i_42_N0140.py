import innovation_runtime as runtime
SPEC={'mode': 'habit', 'activity': 'maintenance', 'hours': 3, 'cents': 0, 'change': 0.02}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
