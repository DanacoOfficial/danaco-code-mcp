// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { EnvSource } from "../../core/index.ts";
import { LOCAL_PREFIX, readBranch } from "../branches.ts";
import type { Branch } from "../branches.ts";

const CATALOG = {
  CATALOG_DIR: "/danaco-nexus/danaco-programs/catalog",
  CATALOG_HOST: "danaco-nexus",
  CATALOG_CACHE_DIR: "",
  CATALOG_SYNC_PROGRAM: "rsync",
  CATALOG_SYNC_SHELL: "ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=30",
  CATALOG_SYNC_INTERVAL_S: 600,
  CATALOG_SYNC_TIMEOUT_S: 300,
} as const;

type CatalogSettings = Branch<typeof CATALOG>;

function readCatalogSettings(env: EnvSource): CatalogSettings {
  return readBranch(env, LOCAL_PREFIX, CATALOG);
}

export { CATALOG, readCatalogSettings };
export type { CatalogSettings };
