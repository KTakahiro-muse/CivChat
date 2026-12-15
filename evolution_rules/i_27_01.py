import innovation_runtime as runtime
SPEC={'mode': 'lab', 'activity': 'research', 'family': 'load', 'lead': 48, 'chars': 1, 'repeats': 2, 'hours': 12, 'cents': 80}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
