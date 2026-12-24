class ApiError(Exception):
    def __init__(self, status, code, message):
        self.status=status; self.code=code; self.message=message

def require(condition, status, code, message):
    if not condition: raise ApiError(status,code,message)
