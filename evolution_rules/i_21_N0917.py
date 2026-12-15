import innovation_runtime as runtime
SPEC={'mode': 'group', 'activity': 'trade', 'kind': 'practice_network', 'dues': 50, 'hours': 10, 'cents': 150}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
