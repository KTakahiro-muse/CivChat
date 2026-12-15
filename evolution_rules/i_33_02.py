import innovation_runtime as runtime
SPEC={'mode': 'lab', 'activity': 'research', 'family': 'load', 'lead': 36, 'chars': 16, 'repeats': 3, 'hours': 16, 'cents': 110}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
