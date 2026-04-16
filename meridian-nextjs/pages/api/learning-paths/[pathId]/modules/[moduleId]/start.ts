import { NextApiRequest, NextApiResponse } from 'next';

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
    const { pathId, moduleId } = req.query;

    if (req.method === 'POST') {
        try {
            const response = await fetch(
                `http://localhost:8000/learning-paths/${pathId}/modules/${moduleId}/start`,
                {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        ...(req.headers.authorization && { Authorization: req.headers.authorization }),
                    },
                }
            );

            const data = await response.json();
            res.status(response.ok ? 200 : response.status).json(data);
        } catch (error) {
            console.error('Error starting module:', error);
            res.status(500).json({ error: 'Failed to start module' });
        }
    } else {
        res.setHeader('Allow', ['POST']);
        res.status(405).json({ error: `Method ${req.method} not allowed` });
    }
}
