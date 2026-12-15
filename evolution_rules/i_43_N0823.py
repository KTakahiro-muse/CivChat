import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'trade', 'kind': 'teaching_material', 'hours': 10, 'cents': 30, 'target': 'trade'}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
