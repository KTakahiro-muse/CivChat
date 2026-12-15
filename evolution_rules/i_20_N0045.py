import innovation_runtime as runtime
SPEC={'mode': 'group', 'activity': 'create', 'kind': 'practice_network', 'dues': 0, 'hours': 5, 'cents': 0}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
