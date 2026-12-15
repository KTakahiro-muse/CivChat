import innovation_runtime as runtime
SPEC={'mode': 'group', 'activity': 'research', 'kind': 'research_pool', 'dues': 180, 'hours': 10, 'cents': 50}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
