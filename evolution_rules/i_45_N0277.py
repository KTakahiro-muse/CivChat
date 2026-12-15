import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'create', 'kind': 'creative_work', 'hours': 12, 'cents': 20}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
