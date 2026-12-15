import innovation_runtime as runtime
SPEC={'mode': 'lab', 'activity': 'research', 'family': 'thermal', 'lead': 72, 'chars': 1, 'repeats': 3, 'hours': 16, 'cents': 100}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
