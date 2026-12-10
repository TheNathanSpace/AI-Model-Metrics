import GithubLink, { hideGithubLink } from "@/app/github-link";
import Home from "@/app/home-client";
import type { PageSearchQuery } from "@/app/filters/filter-query";
import { readPublicSurfaceFlags } from "@/app/server-flags";

export default async function Page(properties: {
    searchParams: Promise<PageSearchQuery>;
}) {
    const initialQuery = await properties.searchParams;
    const githubHidden = await hideGithubLink();
    const githubLink = githubHidden ? false : <GithubLink />;
    const mobileGithubLink = githubHidden ? false : <GithubLink iconOnly />;
    const { publicApiEnabled, mcpEnabled } = await readPublicSurfaceFlags();
    return (
        <Home
            initialQuery={initialQuery}
            githubLink={githubLink}
            mobileGithubLink={mobileGithubLink}
            publicApiEnabled={publicApiEnabled}
            mcpEnabled={mcpEnabled}
        />
    );
}
