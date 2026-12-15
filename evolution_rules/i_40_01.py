import innovation_runtime as runtime
SPEC={'mode': 'record', 'activity': 'research', 'kind': 'research_report', 'hours': 16, 'cents': 75, 'target': 'research'}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
