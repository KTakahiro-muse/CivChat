import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'learn', 'kind': 'teaching_material', 'hours': 10, 'cents': 20, 'target': 'learn'}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
