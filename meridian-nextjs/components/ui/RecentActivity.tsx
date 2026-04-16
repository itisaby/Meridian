import React, { useState, useEffect, useCallback } from 'react'
import {
    GitBranch,
    GitPullRequest,
    GitCommit,
    AlertCircle,
    CheckCircle,
    XCircle,
    Clock,
    User
} from 'lucide-react'

interface GitHubActivity {
    type: 'commit' | 'pull_request' | 'issue' | 'deployment'
    title: string
    description: string
    timestamp: string
    author: {
        name: string
        avatar_url: string
        login: string
    }
    status?: 'success' | 'failure' | 'pending' | 'open' | 'closed'
    url?: string
    sha?: string
}

interface RecentActivityProps {
    repositoryFullName: string
    className?: string
}

export function RecentActivity({ repositoryFullName, className = '' }: RecentActivityProps) {
    const [activities, setActivities] = useState<GitHubActivity[]>([])
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)

    const fetchRecentActivity = useCallback(async () => {
        if (!repositoryFullName || !repositoryFullName.includes('/')) {
            setLoading(false)
            return
        }

        try {
            setLoading(true)
            setError(null)

            const [owner, repo] = repositoryFullName.split('/')
            const token = localStorage.getItem('meridian_token')

            const response = await fetch(`/api/repositories/github/activity/${owner}/${repo}`, {
                headers: {
                    'Authorization': token ? `Bearer ${token}` : '',
                }
            })

            if (response.ok) {
                const data = await response.json()
                setActivities(data.activities || [])
            } else {
                setError('Failed to fetch activity')
            }
        } catch (err) {
            setError('Failed to fetch recent activity')
            console.error('Error fetching activity:', err)
        } finally {
            setLoading(false)
        }
    }, [repositoryFullName])

    useEffect(() => {
        fetchRecentActivity()
    }, [fetchRecentActivity])

    const getActivityIcon = (type: string, status?: string) => {
        switch (type) {
            case 'commit':
                return <GitCommit className="w-4 h-4" />
            case 'pull_request':
                return <GitPullRequest className="w-4 h-4" />
            case 'issue':
                return <AlertCircle className="w-4 h-4" />
            case 'deployment':
                if (status === 'success') return <CheckCircle className="w-4 h-4 text-green-500" />
                if (status === 'failure') return <XCircle className="w-4 h-4 text-red-500" />
                return <Clock className="w-4 h-4 text-yellow-500" />
            default:
                return <GitBranch className="w-4 h-4" />
        }
    }

    const getStatusColor = (status?: string) => {
        switch (status) {
            case 'success': return 'text-green-500'
            case 'failure': return 'text-red-500'
            case 'pending': return 'text-yellow-500'
            case 'open': return 'text-blue-500'
            case 'closed': return 'text-purple-500'
            default: return 'text-gray-400'
        }
    }

    const formatTimeAgo = (timestamp: string) => {
        const now = new Date()
        const time = new Date(timestamp)
        const diffMs = now.getTime() - time.getTime()
        const diffMins = Math.floor(diffMs / (1000 * 60))
        const diffHours = Math.floor(diffMs / (1000 * 60 * 60))
        const diffDays = Math.floor(diffMs / (1000 * 60 * 60 * 24))

        if (diffMins < 1) return 'Just now'
        if (diffMins < 60) return `${diffMins}m ago`
        if (diffHours < 24) return `${diffHours}h ago`
        if (diffDays === 1) return '1 day ago'
        if (diffDays < 30) return `${diffDays} days ago`
        return time.toLocaleDateString()
    }

    if (loading) {
        return (
            <div className={`bg-dark-100 rounded-lg p-6 ${className}`}>
                <h3 className="text-lg font-semibold text-white mb-4">Recent Activity</h3>
                <div className="space-y-4">
                    {[1, 2, 3].map((i) => (
                        <div key={i} className="animate-pulse">
                            <div className="flex items-start space-x-3">
                                <div className="w-8 h-8 bg-gray-600 rounded-full"></div>
                                <div className="flex-1">
                                    <div className="h-4 bg-gray-600 rounded w-3/4"></div>
                                    <div className="h-3 bg-gray-700 rounded w-1/2 mt-2"></div>
                                </div>
                            </div>
                        </div>
                    ))}
                </div>
            </div>
        )
    }

    if (error) {
        return (
            <div className={`bg-dark-100 rounded-lg p-6 ${className}`}>
                <h3 className="text-lg font-semibold text-white mb-4">Recent Activity</h3>
                <div className="text-center text-gray-400">
                    <AlertCircle className="w-8 h-8 mx-auto mb-2" />
                    <p>{error}</p>
                </div>
            </div>
        )
    }

    return (
        <div className={`bg-dark-100 rounded-lg p-6 ${className}`}>
            <div className="flex items-center justify-between mb-6">
                <h3 className="text-lg font-semibold text-white">Recent Activity</h3>
                <div className="text-right">
                    <div className="text-sm text-gray-400">
                        {activities.length} events
                    </div>
                </div>
            </div>

            <div className="space-y-4 max-h-96 overflow-y-auto">
                {activities.map((activity, index) => (
                    <a
                        key={index}
                        href={activity.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="flex items-start space-x-3 group hover:bg-dark-200/50 p-3 rounded-lg transition-colors block"
                    >
                        {/* Avatar */}
                        <div className="flex-shrink-0">
                            {activity.author.avatar_url ? (
                                /* eslint-disable-next-line @next/next/no-img-element */
                                <img
                                    src={activity.author.avatar_url}
                                    alt={activity.author.name}
                                    className="w-8 h-8 rounded-full border border-gray-600"
                                />
                            ) : (
                                <div className="w-8 h-8 rounded-full bg-gray-600 flex items-center justify-center">
                                    <User className="w-4 h-4 text-gray-400" />
                                </div>
                            )}
                        </div>

                        {/* Content */}
                        <div className="flex-1 min-w-0">
                            <div className="flex items-center space-x-2 mb-1">
                                <div className={getStatusColor(activity.status)}>
                                    {getActivityIcon(activity.type, activity.status)}
                                </div>
                                <span className="text-sm font-medium text-white truncate">
                                    {activity.title}
                                </span>
                                {activity.sha && (
                                    <code className="text-xs text-gray-500 bg-gray-800 px-1 rounded">
                                        {activity.sha}
                                    </code>
                                )}
                            </div>

                            <div className="flex items-center justify-between text-xs text-gray-500">
                                <div className="flex items-center space-x-1">
                                    <span>{activity.author.login}</span>
                                </div>
                                <div className="flex items-center space-x-1">
                                    <Clock className="w-3 h-3" />
                                    <span>{formatTimeAgo(activity.timestamp)}</span>
                                </div>
                            </div>
                        </div>

                        {/* Status indicator */}
                        {activity.status && (
                            <div className="flex-shrink-0">
                                <span className={`inline-flex items-center px-2 py-1 rounded-full text-xs font-medium ${activity.status === 'success' ? 'bg-green-500/20 text-green-400' :
                                        activity.status === 'failure' ? 'bg-red-500/20 text-red-400' :
                                            activity.status === 'pending' ? 'bg-yellow-500/20 text-yellow-400' :
                                                activity.status === 'open' ? 'bg-blue-500/20 text-blue-400' :
                                                    activity.status === 'closed' ? 'bg-purple-500/20 text-purple-400' :
                                                        'bg-gray-500/20 text-gray-400'
                                    }`}>
                                    {activity.status}
                                </span>
                            </div>
                        )}
                    </a>
                ))}
            </div>

            {activities.length === 0 && (
                <div className="text-center text-gray-400 py-8">
                    <GitBranch className="w-8 h-8 mx-auto mb-2" />
                    <p>No recent activity</p>
                </div>
            )}
        </div>
    )
}
