import innovation_runtime as runtime
SPEC={'mode': 'group', 'activity': 'publication', 'kind': 'practice_network', 'dues': 20, 'hours': 8, 'cents': 10}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
