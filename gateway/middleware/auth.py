# shared authentication middleware 

# use across all services in the gateway. It checks for the presence of a valid JWT token in the request headers and verifies it.
#  If the token is valid, it allows the request to proceed; 
# otherwise, it returns an unauthorized error
