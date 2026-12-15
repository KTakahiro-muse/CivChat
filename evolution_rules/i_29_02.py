import innovation_runtime as runtime
SPEC={'mode': 'lab', 'activity': 'research', 'family': 'calibration', 'lead': 36, 'chars': 16, 'repeats': 2, 'hours': 14, 'cents': 100}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
