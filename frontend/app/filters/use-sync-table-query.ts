"use client";

import {
    pageSearchQueryFromString,
    parseTableQuery,
    serializeTableQuery,
    TableQueryState,
} from "@/app/filters/filter-query";
import { useEffect, useRef } from "react";

/**
 * Quiet period that keeps a typing run or a range drag on one history entry.
 * A change to some other parameter starts a new entry immediately.
 */
const HISTORY_BURST_MS = 300;

/**
 * Keep the address bar aligned with the table setup.
 * Each settled change pushes a history entry so Back and Forward restore it.
 * Passing the current history entry (it carries Next's `__NA` marker) updates
 * the URL without a Next.js navigation. Further edits to those same parameters
 * replace that entry until the burst goes quiet.
 */
export function useSyncTableQuery(
    state: TableQueryState,
    onHistoryState: (state: TableQueryState) => void,
): void {
    const query = serializeTableQuery(state);
    const onHistoryStateReference = useRef(onHistoryState);
    const previousQuery = useRef<string | null>(null);
    const preBurstQuery = useRef(query);
    const burstParameterNames = useRef(new Set<string>());
    const burstOpen = useRef(false);
    const restoringHistory = useRef(false);
    const burstTimer = useRef<ReturnType<typeof setTimeout> | undefined>(
        undefined,
    );

    useEffect(() => {
        onHistoryStateReference.current = onHistoryState;
    }, [onHistoryState]);

    useEffect(() => {
        const onPopState = () => {
            burstOpen.current = false;
            burstParameterNames.current = new Set();
            if (burstTimer.current !== undefined) {
                clearTimeout(burstTimer.current);
                burstTimer.current = undefined;
            }
            restoringHistory.current = true;
            onHistoryStateReference.current(
                parseTableQuery(
                    pageSearchQueryFromString(globalThis.location.search),
                ),
            );
        };
        globalThis.addEventListener("popstate", onPopState);
        return () => {
            globalThis.removeEventListener("popstate", onPopState);
            if (burstTimer.current !== undefined) {
                clearTimeout(burstTimer.current);
                burstTimer.current = undefined;
            }
        };
    }, []);

    useEffect(() => {
        const next = urlForQuery(query);
        if (next === undefined) {
            restoringHistory.current = false;
            previousQuery.current = query;
            if (!burstOpen.current) {
                preBurstQuery.current = query;
            }
            return;
        }
        if (restoringHistory.current || previousQuery.current === null) {
            restoringHistory.current = false;
            burstOpen.current = false;
            burstParameterNames.current = new Set();
            commitHistory("replaceState", next);
            previousQuery.current = query;
            preBurstQuery.current = query;
            return;
        }

        const prior = previousQuery.current;
        const changedFromBurst = changedParameterNames(
            preBurstQuery.current,
            query,
        );
        if (
            burstOpen.current &&
            isSubset(changedFromBurst, burstParameterNames.current)
        ) {
            commitHistory("replaceState", next);
        } else {
            commitHistory("pushState", next);
            preBurstQuery.current = prior;
            burstParameterNames.current = changedParameterNames(prior, query);
            burstOpen.current = true;
        }
        previousQuery.current = query;
        if (burstTimer.current !== undefined) {
            clearTimeout(burstTimer.current);
        }
        burstTimer.current = setTimeout(() => {
            burstTimer.current = undefined;
            burstOpen.current = false;
            burstParameterNames.current = new Set();
        }, HISTORY_BURST_MS);
    }, [query]);
}

function urlForQuery(query: string): string | undefined {
    const nextUrl = new URL(globalThis.location.href);
    nextUrl.search = query;
    if (nextUrl.href === globalThis.location.href) {
        return undefined;
    }
    return `${nextUrl.pathname}${nextUrl.search}${nextUrl.hash}`;
}

function commitHistory(
    method: "pushState" | "replaceState",
    url: string,
): void {
    globalThis.history[method](globalThis.history.state, "", url);
}

function changedParameterNames(left: string, right: string): Set<string> {
    const leftValues = parameterValues(left);
    const rightValues = parameterValues(right);
    const names = new Set<string>();
    for (const key of leftValues.keys()) {
        if (leftValues.get(key) !== rightValues.get(key)) {
            names.add(key);
        }
    }
    for (const key of rightValues.keys()) {
        if (leftValues.get(key) !== rightValues.get(key)) {
            names.add(key);
        }
    }
    return names;
}

function parameterValues(query: string): Map<string, string> {
    const parameters = new URLSearchParams(query);
    const grouped = new Map<string, string[]>();
    for (const [key, value] of parameters) {
        const values = grouped.get(key);
        if (values === undefined) {
            grouped.set(key, [value]);
        } else {
            values.push(value);
        }
    }
    const joined = new Map<string, string>();
    for (const [key, values] of grouped) {
        joined.set(key, values.join("\0"));
    }
    return joined;
}

function isSubset(
    keys: ReadonlySet<string>,
    allowed: ReadonlySet<string>,
): boolean {
    for (const key of keys) {
        if (!allowed.has(key)) {
            return false;
        }
    }
    return true;
}
