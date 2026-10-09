FROM postgres:16-alpine

COPY docker-entrypoint-wrapper.sh /usr/local/bin/social-db-entrypoint
RUN chmod 755 /usr/local/bin/social-db-entrypoint

ENTRYPOINT ["social-db-entrypoint"]
CMD ["postgres"]
