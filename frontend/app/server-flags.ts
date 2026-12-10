import { connection } from "next/server";

function isTruthy(value: string | undefined): boolean {
    const raw = (value ?? "").trim().toLowerCase();
    return raw === "1" || raw === "true" || raw === "yes" || raw === "on";
}

/** Read opt-in public API and MCP flags on the server at request time. */
export async function readPublicSurfaceFlags(): Promise<{
    publicApiEnabled: boolean;
    mcpEnabled: boolean;
}> {
    await connection();
    return {
        publicApiEnabled: isTruthy(process.env["ENABLE_PUBLIC_API"]),
        mcpEnabled: isTruthy(process.env["ENABLE_MCP"]),
    };
}
