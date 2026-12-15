/* static_serve.h: interface of the static file handler (static_serve.c).
   Copied unchanged from examples/static/static_serve.h in murolang/muro-http at
   commit 2f0b86d0f4fb73b0899be3ad3681bebdd314ed14 (MIT License,
   Copyright (c) 2026 Murolang; see LICENSE in this folder). It targets
   the C host API of muro-http at that commit. */
#line 1
#ifndef STATIC_SERVE_H
#define STATIC_SERVE_H

#include "muro_http.h"

/* Open dir as the /static root. name is the log prefix. 0 ok, -1 and
   a line on stderr on failure. */
int static_serve_open(const char *dir, const char *name);
void static_serve_close(void);
int static_serve_on_req(const MuroHttpRequest *req, MuroHttpResponse *resp, void *user);

#endif
