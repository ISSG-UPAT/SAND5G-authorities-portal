import httpx


class TheHiveError(Exception):
    pass


class TheHiveAuthError(TheHiveError):
    pass


class TheHiveNotFoundError(TheHiveError):
    pass


class TheHiveClient:
    # Name of the TheHive-4 task used to carry authority comments as task logs,
    # since TheHive 4 has no native case-comment resource (see add_comment).
    AUTHORITY_TASK_TITLE = "Authority communication"

    def __init__(
        self,
        base_url: str,
        api_token: str | None = None,
        organization: str | None = None,
        timeout: float = 30.0,
        verify_tls: bool = True,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_token = api_token
        self.organization = organization
        self.timeout = timeout
        self.verify_tls = verify_tls
        self._major_version: int | None = None

    @property
    def _headers(self) -> dict[str, str]:
        h: dict[str, str] = {"Content-Type": "application/json"}
        if self.api_token:
            h["Authorization"] = f"Bearer {self.api_token}"
        if self.organization:
            h["X-Organisation"] = self.organization
        return h

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def _raise_for_status(self, r: httpx.Response) -> None:
        if r.status_code == 401:
            raise TheHiveAuthError(f"TheHive authentication failed (401): {r.text[:200]}")
        if r.status_code == 404:
            raise TheHiveNotFoundError(f"TheHive resource not found (404): {r.text[:200]}")
        if r.status_code >= 400:
            raise TheHiveError(f"TheHive error {r.status_code}: {r.text[:200]}")

    async def health(self) -> dict:
        async with httpx.AsyncClient(timeout=10.0, verify=self.verify_tls) as c:
            r = await c.get(self._url("/api/status"), headers=self._headers)
            self._raise_for_status(r)
            return r.json()

    async def get_current_user(self) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
            r = await c.get(self._url("/api/user/current"), headers=self._headers)
            self._raise_for_status(r)
            return r.json()

    async def create_case(self, payload: dict) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
            r = await c.post(self._url("/api/case"), json=payload, headers=self._headers)
            self._raise_for_status(r)
            body = r.json()
            # Normalize: some TheHive versions return _id, some return id
            if "id" not in body and "_id" in body:
                body["id"] = body["_id"]
            return body

    async def get_case(self, case_id: str) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
            r = await c.get(self._url(f"/api/case/{case_id}"), headers=self._headers)
            self._raise_for_status(r)
            return r.json()

    async def delete_case(self, case_id: str) -> dict:
        """Delete a case. Tolerates 404 so re-deleting an already-gone case is a no-op."""
        async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
            r = await c.delete(self._url(f"/api/case/{case_id}"), headers=self._headers)
            if r.status_code >= 400 and r.status_code != 404:
                self._raise_for_status(r)
            return {"status_code": r.status_code}

    async def update_case(self, case_id: str, payload: dict) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
            r = await c.patch(self._url(f"/api/case/{case_id}"), json=payload, headers=self._headers)
            if r.status_code >= 400:
                self._raise_for_status(r)
            if not r.content:
                return {"status_code": r.status_code}
            try:
                return r.json()
            except Exception:
                return {"status_code": r.status_code, "text": r.text}

    # ── search ───────────────────────────────────────────────────────────────

    async def search_cases(
        self,
        query: dict | None = None,
        range_: str = "0-200",
        sort: str = "-createdAt",
        organization: str | None = None,
    ) -> list[dict]:
        """Search cases visible to the authenticated user.

        TheHive 4's query-DSL search; an empty ``query`` matches everything.

        ``organization`` overrides X-Organisation for this one call only (built
        from self._headers, not by mutating self.organization, since that
        instance attribute is shared across concurrent async calls). Used by
        the authorities dashboard to fetch one operator org's cases at a time
        when its account has been granted membership in multiple orgs — see
        README.md. Omit it to use the client's own default org context
        (self.organization, if set).
        """
        headers = dict(self._headers)
        if organization:
            headers["X-Organisation"] = organization
        async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
            r = await c.post(
                self._url("/api/case/_search"),
                params={"range": range_, "sort": sort},
                json={"query": query or {}},
                headers=headers,
            )
            self._raise_for_status(r)
            return r.json()

    # ── tasks ────────────────────────────────────────────────────────────────

    async def create_task(self, case_id: str, payload: dict, organization: str | None = None) -> dict:
        headers = dict(self._headers)
        if organization:
            headers["X-Organisation"] = organization
        async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
            r = await c.post(self._url(f"/api/case/{case_id}/task"), json=payload, headers=headers)
            self._raise_for_status(r)
            body = r.json()
            if "id" not in body and "_id" in body:
                body["id"] = body["_id"]
            return body

    async def list_tasks(self, case_id: str, range_: str = "0-200", organization: str | None = None) -> list[dict]:
        body = {"query": {"_and": [{"_parent": {"_type": "case", "_query": {"_id": case_id}}}]}}
        headers = dict(self._headers)
        if organization:
            headers["X-Organisation"] = organization
        async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
            r = await c.post(
                self._url("/api/case/task/_search"),
                params={"range": range_},
                json=body,
                headers=headers,
            )
            self._raise_for_status(r)
            return r.json()

    async def add_task_log(self, task_id: str, message: str, organization: str | None = None) -> dict:
        headers = dict(self._headers)
        if organization:
            headers["X-Organisation"] = organization
        async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
            r = await c.post(
                self._url(f"/api/case/task/{task_id}/log"),
                json={"message": message},
                headers=headers,
            )
            self._raise_for_status(r)
            body = r.json()
            if "id" not in body and "_id" in body:
                body["id"] = body["_id"]
            return body

    async def list_task_logs(
        self, task_id: str, range_: str = "0-200", organization: str | None = None
    ) -> list[dict]:
        body = {"query": {"_and": [{"_parent": {"_type": "case_task", "_query": {"_id": task_id}}}]}}
        headers = dict(self._headers)
        if organization:
            headers["X-Organisation"] = organization
        async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
            r = await c.post(
                self._url("/api/case/task/log/_search"),
                params={"range": range_},
                json=body,
                headers=headers,
            )
            self._raise_for_status(r)
            return r.json()

    # ── observables (used for the reports/evidence library) ────────────────────

    async def list_observables(
        self, case_id: str, range_: str = "0-200", organization: str | None = None
    ) -> list[dict]:
        body = {"query": {"_and": [{"_parent": {"_type": "case", "_query": {"_id": case_id}}}]}}
        headers = dict(self._headers)
        if organization:
            headers["X-Organisation"] = organization
        async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
            r = await c.post(
                self._url("/api/case/artifact/_search"),
                params={"range": range_},
                json=body,
                headers=headers,
            )
            self._raise_for_status(r)
            return r.json()

    # ── comments ─────────────────────────────────────────────────────────────
    #
    # TheHive 5 has a native case-comment resource; TheHive 4 (the version this
    # repo deploys, see deploy/tools/hive/docker-compose.yml) does not, so a
    # "comment" there is a log entry on a dedicated AUTHORITY_TASK_TITLE task —
    # the closest TheHive-4 primitive to a free-text case discussion thread.

    async def major_version(self) -> int:
        """Return and cache TheHive's major version, read from GET /api/status."""
        if self._major_version is None:
            info = await self.health()
            version = str((info.get("versions") or {}).get("TheHive") or "4")
            try:
                self._major_version = int(version.split(".")[0])
            except (ValueError, IndexError):
                self._major_version = 4
        return self._major_version

    async def _authority_task_id(self, case_id: str, organization: str | None = None) -> str:
        tasks = await self.list_tasks(case_id, organization=organization)
        task = next((t for t in tasks if t.get("title") == self.AUTHORITY_TASK_TITLE), None)
        if task is None:
            task = await self.create_task(
                case_id, {"title": self.AUTHORITY_TASK_TITLE, "status": "InProgress"}, organization=organization
            )
        task_id = task.get("id") or task.get("_id")
        if not task_id:
            raise TheHiveError(f"Could not resolve {self.AUTHORITY_TASK_TITLE!r} task id for case {case_id!r}")
        return task_id

    async def add_comment(self, case_id: str, message: str, organization: str | None = None) -> dict:
        """``organization`` overrides X-Organisation for this call (same
        per-call pattern as search_cases) — needed because a case discovered
        under one operator's org via search_cases(organization=...) isn't
        necessarily visible/writable under the client's own default org."""
        if await self.major_version() >= 5:
            headers = dict(self._headers)
            if organization:
                headers["X-Organisation"] = organization
            async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
                r = await c.post(
                    self._url(f"/api/v1/case/{case_id}/comment"),
                    json={"message": message},
                    headers=headers,
                )
                self._raise_for_status(r)
                return r.json()
        task_id = await self._authority_task_id(case_id, organization=organization)
        log = await self.add_task_log(task_id, message, organization=organization)
        log["taskId"] = task_id
        return log

    async def list_comments(self, case_id: str, organization: str | None = None) -> list[dict]:
        if await self.major_version() >= 5:
            headers = dict(self._headers)
            if organization:
                headers["X-Organisation"] = organization
            async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify_tls) as c:
                r = await c.get(self._url(f"/api/v1/case/{case_id}/comment"), headers=headers)
                self._raise_for_status(r)
                return r.json()
        tasks = await self.list_tasks(case_id, organization=organization)
        task = next((t for t in tasks if t.get("title") == self.AUTHORITY_TASK_TITLE), None)
        if task is None:
            return []
        task_id = task.get("id") or task.get("_id")
        return await self.list_task_logs(task_id, organization=organization)
