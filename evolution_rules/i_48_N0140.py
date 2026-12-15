import innovation_runtime as runtime
SPEC={'mode': 'trial', 'activity': 'maintenance', 'hours': 8, 'cents': 15}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
