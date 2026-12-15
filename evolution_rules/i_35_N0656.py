import innovation_runtime as runtime
SPEC={'mode': 'group', 'activity': 'training', 'kind': 'practice_network', 'dues': 20, 'hours': 10, 'cents': 20}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
