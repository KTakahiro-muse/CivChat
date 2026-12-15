import innovation_runtime as runtime
SPEC={'mode': 'lab', 'activity': 'research', 'family': 'calibration', 'lead': 18, 'chars': 12, 'repeats': 3, 'hours': 14, 'cents': 80}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
