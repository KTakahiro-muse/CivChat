import innovation_runtime as runtime
SPEC={'mode': 'group', 'activity': 'learn', 'kind': 'knowledge_commons', 'dues': 25, 'hours': 8, 'cents': 20}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
