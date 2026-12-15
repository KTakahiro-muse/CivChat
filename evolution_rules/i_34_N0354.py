import innovation_runtime as runtime
SPEC={'mode': 'habit', 'activity': 'learn', 'hours': 3, 'cents': 0, 'change': 0.015, 'cross': True}
def self_test():return runtime.validate(SPEC)
def on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)
