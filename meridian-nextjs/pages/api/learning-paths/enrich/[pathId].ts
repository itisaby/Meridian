import type { NextApiRequest, NextApiResponse } from 'next';

const BACKEND_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export default async function handler(
    req: NextApiRequest,
    res: NextApiResponse
) {
    if (req.method !== 'POST') {
        return res.status(405).json({ error: 'Method not allowed' });
    }

    const { pathId } = req.query;

    if (!pathId || typeof pathId !== 'string') {
        return res.status(400).json({ error: 'Missing pathId parameter' });
    }

    try {
        // Forward the authorization header from the client
        const headers: Record<string, string> = {
            'Content-Type': 'application/json',
        };

        const authHeader = req.headers.authorization;
        if (authHeader) {
            headers['Authorization'] = authHeader;
        }

        const response = await fetch(`${BACKEND_URL}/learning-paths/enrich/${pathId}`, {
            method: 'POST',
            headers,
            body: JSON.stringify(req.body || {}),
        });

        const data = await response.json();

        if (!response.ok) {
            return res.status(response.status).json(data);
        }

        return res.status(200).json(data);
    } catch (error) {
        console.error('Error proxying enrichment request:', error);
        return res.status(500).json({
            error: 'Failed to connect to backend',
            detail: error instanceof Error ? error.message : 'Unknown error',
        });
    }
}
