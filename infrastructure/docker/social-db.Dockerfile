FROM postgres:16-alpine
RUN apk add --no-cache gettext 

# gettext is needed for envsubst for env variable substitution in the entrypoint script