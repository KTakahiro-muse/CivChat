import innovation_runtime as runtime
SPEC={'mode': 'group', 'activity': 'aid', 'kind': 'mutual_aid', 'dues': 150, 'hours': 8, 'cents': 20}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
