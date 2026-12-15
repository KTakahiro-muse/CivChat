import innovation_runtime as runtime
SPEC={'mode': 'group', 'activity': 'aid', 'kind': 'mutual_aid', 'dues': 120, 'hours': 10, 'cents': 25}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
