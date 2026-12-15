import innovation_runtime as runtime
SPEC={'mode': 'group', 'activity': 'learn', 'kind': 'knowledge_commons', 'dues': 30, 'hours': 7, 'cents': 25}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
