import innovation_runtime as runtime
SPEC={'mode': 'tool', 'activity': 'research', 'hours': 20, 'cents': 80}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
