import { connection } from "next/server";
import type { CSSProperties } from "react";
import GithubLogo from "@/app/github-logo";

/** Compose / process env. Not `NEXT_PUBLIC_`, so the value stays on the server. */
const HIDE_GITHUB_LINK = "HIDE_GITHUB_LINK";

const anchorStyle: CSSProperties = {
    color: "inherit",
    fontSize: "inherit",
    lineHeight: "inherit",
    display: "inline-flex",
    alignItems: "center",
    columnGap: "0.35em",
    width: "max-content",
    whiteSpace: "nowrap",
    textDecoration: "underline",
    textDecorationColor: "inherit",
};

const iconOnlyAnchorStyle: CSSProperties = {
    color: "inherit",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    width: "40px",
    height: "40px",
    borderRadius: "9999px",
    flex: "0 0 auto",
    textDecoration: "none",
};

function isTruthy(value: string | undefined): boolean {
    const raw = (value ?? "").trim().toLowerCase();
    return raw === "1" || raw === "true" || raw === "yes" || raw === "on";
}

/** True when the GitHub link must be left out of the document. */
export async function hideGithubLink(): Promise<boolean> {
    await connection();
    return isTruthy(process.env[HIDE_GITHUB_LINK]);
}

/**
 * Server-rendered link. Renders nothing when `HIDE_GITHUB_LINK` is set, so the
 * URL is not part of the response. Import this only from a Server Component.
 */
export default async function GithubLink({
    iconOnly = false,
}: {
    iconOnly?: boolean;
} = {}) {
    if (await hideGithubLink()) {
        return false;
    }
    if (iconOnly) {
        return (
            <a
                href="https://github.com/TheNathanSpace/AI-Model-Metrics"
                className="mobile-header-github"
                aria-label="View on GitHub"
                title="View on GitHub"
                target="_blank"
                rel="noopener noreferrer"
                style={iconOnlyAnchorStyle}
            >
                <GithubLogo />
            </a>
        );
    }
    return (
        <a
            href="https://github.com/TheNathanSpace/AI-Model-Metrics"
            className="side-brand-link font-mono!"
            target="_blank"
            rel="noopener noreferrer"
            style={anchorStyle}
        >
            <span className="font-mono!">View on GitHub</span>
            <GithubLogo />
        </a>
    );
}
