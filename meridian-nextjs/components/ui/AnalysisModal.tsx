import React, { useState } from 'react'
import { X, Loader2, Brain, CheckCircle, AlertCircle, Server, Cpu, GitBranch, Zap, Terminal, ArrowRight, BookOpen, Youtube, Search } from 'lucide-react'

interface Repository {
    id: string
    name: string
    full_name: string
    html_url: string
    description?: string
    language?: string
}

interface PrefetchCall {
    server: string
    tool: string
    path: string
    success: boolean
}

interface AgentToolCall {
    server: string
    tool: string
    input_summary: string
}

interface ServerInfo {
    name: string
    tools_count: number
    status: string
}

interface TimelineStep {
    step: string
    detail: string
}

interface OrchestrationLog {
    servers_used: ServerInfo[]
    prefetch_calls: PrefetchCall[]
    agent_tool_calls: AgentToolCall[]
    total_mcp_calls: number
    agent_turns: number
    analysis_method: string
    model_used: string | null
    timeline: TimelineStep[]
}

interface AnalysisModalProps {
    isOpen: boolean
    onClose: () => void
    repository: Repository | null
    onAnalysisComplete: () => void
}

const stepIcons: Record<string, React.ReactNode> = {
    start: <Zap className="h-4 w-4 text-yellow-400" />,
    mcp_connect: <Server className="h-4 w-4 text-blue-400" />,
    prefetch_start: <GitBranch className="h-4 w-4 text-purple-400" />,
    prefetch_complete: <CheckCircle className="h-4 w-4 text-green-400" />,
    agent_start: <Cpu className="h-4 w-4 text-cyan-400" />,
    agent_tools: <Terminal className="h-4 w-4 text-orange-400" />,
    agent_complete: <CheckCircle className="h-4 w-4 text-green-400" />,
    complete: <CheckCircle className="h-4 w-4 text-green-500" />,
    fallback: <AlertCircle className="h-4 w-4 text-yellow-500" />,
    error: <AlertCircle className="h-4 w-4 text-red-500" />,
    agent_error: <AlertCircle className="h-4 w-4 text-red-500" />,
    cache_hit: <Zap className="h-4 w-4 text-green-400" />,
    learning_paths_start: <BookOpen className="h-4 w-4 text-indigo-400" />,
    learning_paths_content: <Youtube className="h-4 w-4 text-red-400" />,
    learning_paths_complete: <CheckCircle className="h-4 w-4 text-green-400" />,
    learning_paths_skipped: <AlertCircle className="h-4 w-4 text-yellow-500" />,
    learning_paths_error: <AlertCircle className="h-4 w-4 text-red-500" />,
}

export const AnalysisModal: React.FC<AnalysisModalProps> = ({
    isOpen,
    onClose,
    repository,
    onAnalysisComplete
}) => {
    const [isAnalyzing, setIsAnalyzing] = useState(false)
    const [liveStage, setLiveStage] = useState('')
    const [error, setError] = useState('')
    const [selectedPersona, setSelectedPersona] = useState('DevOps Engineer')
    const [orchestrationLog, setOrchestrationLog] = useState<OrchestrationLog | null>(null)
    const [analysisComplete, setAnalysisComplete] = useState(false)

    const personas = [
        'DevOps Engineer',
        'Security Expert',
        'Software Architect',
        'Project Manager',
        'Student',
        'Startup Founder'
    ]

    const startAnalysis = async () => {
        if (!repository) return

        setIsAnalyzing(true)
        setError('')
        setOrchestrationLog(null)
        setAnalysisComplete(false)

        // Show live progress stages while waiting for the API
        const stages = [
            'Connecting to MCP servers...',
            'Spawning GitHub MCP server (stdio)...',
            'Pre-fetching repository structure via GitHub MCP...',
            'Sending data to Claude Agent SDK...',
            'Claude analyzing DevOps maturity...',
            'Generating personalized learning paths...',
            'Fetching YouTube tutorials via MCP...',
            'Searching articles via Brave Search MCP...',
        ]
        let stageIdx = 0
        setLiveStage(stages[0])
        const interval = setInterval(() => {
            stageIdx++
            if (stageIdx < stages.length) {
                setLiveStage(stages[stageIdx])
            }
        }, 3000)

        try {
            const response = await fetch('/api/ai/analyze-repository', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${localStorage.getItem('meridian_token')}`
                },
                body: JSON.stringify({
                    repo_url: repository.html_url,
                    repo_full_name: repository.full_name,
                    persona: selectedPersona,
                    force_refresh: true
                })
            })

            clearInterval(interval)
            const data = await response.json()

            if (data.orchestration_log) {
                const log = data.orchestration_log
                log.learning_paths_count = data.learning_paths?.length ?? 0
                setOrchestrationLog(log)
            }

            if (data.status === 'success') {
                setAnalysisComplete(true)
                setLiveStage(data.is_cached ? 'Using cached analysis!' : 'Analysis complete!')
                onAnalysisComplete()

                const targetUrl = `/enhanced-dashboard?repo=${encodeURIComponent(repository.full_name)}&persona=${encodeURIComponent(selectedPersona)}`
                const delay = data.is_cached ? 2000 : 4000
                setTimeout(() => {
                    // If already on enhanced-dashboard, just reload to refresh data
                    if (window.location.pathname === '/enhanced-dashboard') {
                        window.location.href = targetUrl
                    } else {
                        window.location.href = targetUrl
                    }
                }, delay)
            } else {
                setError(data.message || 'Analysis failed')
                setIsAnalyzing(false)
            }

        } catch (err) {
            clearInterval(interval)
            console.error('Analysis error:', err)
            setError('Network error occurred during analysis')
            setIsAnalyzing(false)
        }
    }

    if (!isOpen) return null

    return (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
            <div className="bg-gray-900 border border-gray-700 rounded-xl shadow-2xl max-w-2xl w-full mx-4 max-h-[90vh] overflow-hidden">
                {/* Header */}
                <div className="flex items-center justify-between p-5 border-b border-gray-700">
                    <div className="flex items-center space-x-3">
                        <div className="p-2 bg-blue-500/20 rounded-lg">
                            <Brain className="h-5 w-5 text-blue-400" />
                        </div>
                        <div>
                            <h2 className="text-lg font-bold text-white">
                                AI Repository Analysis
                            </h2>
                            <p className="text-xs text-gray-400">Powered by Claude Agent SDK + MCP</p>
                        </div>
                    </div>
                    {!isAnalyzing && (
                        <button
                            onClick={onClose}
                            className="text-gray-400 hover:text-gray-200 transition-colors"
                        >
                            <X className="h-5 w-5" />
                        </button>
                    )}
                </div>

                {/* Content */}
                <div className="p-5 overflow-y-auto max-h-[calc(90vh-80px)]">
                    {!isAnalyzing ? (
                        <div className="space-y-5">
                            {/* Repository Info */}
                            <div className="bg-gray-800/50 border border-gray-700 rounded-lg p-4">
                                <h3 className="font-semibold text-white mb-1">
                                    {repository?.name}
                                </h3>
                                <p className="text-sm text-gray-400 mb-2">
                                    {repository?.description || 'No description available'}
                                </p>
                                <div className="flex items-center space-x-4 text-xs text-gray-500">
                                    <span className="flex items-center space-x-1">
                                        <span className="w-2 h-2 rounded-full bg-blue-400 inline-block"></span>
                                        <span>{repository?.language || 'Unknown'}</span>
                                    </span>
                                    <span>{repository?.full_name}</span>
                                </div>
                            </div>

                            {/* Persona Selection */}
                            <div>
                                <label className="block text-sm font-medium text-gray-300 mb-2">
                                    Analysis Perspective
                                </label>
                                <select
                                    value={selectedPersona}
                                    onChange={(e) => setSelectedPersona(e.target.value)}
                                    className="w-full px-3 py-2 bg-gray-800 border border-gray-600 text-white rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                                >
                                    {personas.map(persona => (
                                        <option key={persona} value={persona}>
                                            {persona}
                                        </option>
                                    ))}
                                </select>
                            </div>

                            {/* MCP Architecture Info */}
                            <div className="bg-gray-800/30 border border-gray-700/50 rounded-lg p-4">
                                <h4 className="text-sm font-medium text-gray-300 mb-3 flex items-center space-x-2">
                                    <Server className="h-4 w-4 text-blue-400" />
                                    <span>MCP Orchestration Pipeline</span>
                                </h4>
                                <div className="flex items-center text-xs text-gray-400 space-x-2 flex-wrap gap-y-1">
                                    <span className="bg-purple-500/20 text-purple-300 px-2 py-1 rounded">GitHub MCP</span>
                                    <ArrowRight className="h-3 w-3" />
                                    <span className="bg-cyan-500/20 text-cyan-300 px-2 py-1 rounded">Claude Agent SDK</span>
                                    <ArrowRight className="h-3 w-3" />
                                    <span className="bg-green-500/20 text-green-300 px-2 py-1 rounded">DevOps Analysis</span>
                                    <ArrowRight className="h-3 w-3" />
                                    <span className="bg-red-500/20 text-red-300 px-2 py-1 rounded">YouTube MCP</span>
                                    <span className="text-gray-600">+</span>
                                    <span className="bg-orange-500/20 text-orange-300 px-2 py-1 rounded">Brave Search MCP</span>
                                    <ArrowRight className="h-3 w-3" />
                                    <span className="bg-indigo-500/20 text-indigo-300 px-2 py-1 rounded">Learning Paths</span>
                                </div>
                                <p className="text-xs text-gray-500 mt-2">
                                    Repo data via GitHub MCP, analyzed by Claude, then learning paths auto-generated with real YouTube & article resources
                                </p>
                            </div>

                            {error && (
                                <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-3 flex items-center space-x-2">
                                    <AlertCircle className="h-4 w-4 text-red-400 flex-shrink-0" />
                                    <p className="text-sm text-red-300">{error}</p>
                                </div>
                            )}

                            {/* Action Button */}
                            <button
                                onClick={startAnalysis}
                                className="w-full bg-blue-600 text-white py-3 rounded-lg hover:bg-blue-700 transition-colors font-medium flex items-center justify-center space-x-2"
                            >
                                <Brain className="h-5 w-5" />
                                <span>Start AI Analysis</span>
                            </button>
                        </div>
                    ) : (
                        <div className="space-y-4">
                            {/* Live Progress Header */}
                            <div className="flex items-center space-x-3">
                                {!analysisComplete ? (
                                    <Loader2 className="h-6 w-6 text-blue-400 animate-spin flex-shrink-0" />
                                ) : (
                                    <CheckCircle className="h-6 w-6 text-green-400 flex-shrink-0" />
                                )}
                                <div>
                                    <h3 className="text-base font-semibold text-white">
                                        {analysisComplete ? 'Analysis Complete' : `Analyzing ${repository?.name}`}
                                    </h3>
                                    <p className="text-sm text-gray-400">{liveStage}</p>
                                </div>
                            </div>

                            {/* Orchestration Log — shown once response arrives */}
                            {orchestrationLog && (
                                <div className="space-y-3">
                                    {/* Summary Stats */}
                                    <div className="grid grid-cols-4 gap-3">
                                        <div className="bg-gray-800/50 border border-gray-700 rounded-lg p-3 text-center">
                                            <div className="text-2xl font-bold text-blue-400">{orchestrationLog.servers_used.length}</div>
                                            <div className="text-xs text-gray-400">MCP Servers</div>
                                        </div>
                                        <div className="bg-gray-800/50 border border-gray-700 rounded-lg p-3 text-center">
                                            <div className="text-2xl font-bold text-purple-400">{orchestrationLog.total_mcp_calls}</div>
                                            <div className="text-xs text-gray-400">Tool Calls</div>
                                        </div>
                                        <div className="bg-gray-800/50 border border-gray-700 rounded-lg p-3 text-center">
                                            <div className="text-2xl font-bold text-cyan-400">{orchestrationLog.agent_turns}</div>
                                            <div className="text-xs text-gray-400">Agent Turns</div>
                                        </div>
                                        <div className="bg-gray-800/50 border border-gray-700 rounded-lg p-3 text-center">
                                            <div className="text-2xl font-bold text-indigo-400">
                                                {(orchestrationLog as any).learning_paths_count ?? '—'}
                                            </div>
                                            <div className="text-xs text-gray-400">Learning Paths</div>
                                        </div>
                                    </div>

                                    {/* Connected Servers */}
                                    {orchestrationLog.servers_used.length > 0 && (
                                        <div className="bg-gray-800/30 border border-gray-700/50 rounded-lg p-3">
                                            <h4 className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-2">
                                                Connected MCP Servers
                                            </h4>
                                            <div className="space-y-1.5">
                                                {orchestrationLog.servers_used.map((server, i) => (
                                                    <div key={i} className="flex items-center justify-between text-sm">
                                                        <div className="flex items-center space-x-2">
                                                            <span className="w-2 h-2 rounded-full bg-green-400"></span>
                                                            <span className="text-white font-mono">{server.name}</span>
                                                        </div>
                                                        <span className="text-gray-500 text-xs">{server.tools_count} tools</span>
                                                    </div>
                                                ))}
                                            </div>
                                        </div>
                                    )}

                                    {/* Pre-fetch Calls */}
                                    {orchestrationLog.prefetch_calls.length > 0 && (
                                        <div className="bg-gray-800/30 border border-gray-700/50 rounded-lg p-3">
                                            <h4 className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-2">
                                                Pre-fetch MCP Calls (GitHub MCP Server)
                                            </h4>
                                            <div className="space-y-1">
                                                {orchestrationLog.prefetch_calls.map((call, i) => (
                                                    <div key={i} className="flex items-center text-xs font-mono">
                                                        <span className={`mr-2 ${call.success ? 'text-green-400' : 'text-red-400'}`}>
                                                            {call.success ? '>' : 'x'}
                                                        </span>
                                                        <span className="text-cyan-300">{call.tool}</span>
                                                        <span className="text-gray-500 mx-1">(</span>
                                                        <span className="text-yellow-300">{call.path || '/'}</span>
                                                        <span className="text-gray-500">)</span>
                                                        <span className={`ml-auto text-xs ${call.success ? 'text-green-500' : 'text-red-500'}`}>
                                                            {call.success ? 'OK' : 'FAIL'}
                                                        </span>
                                                    </div>
                                                ))}
                                            </div>
                                        </div>
                                    )}

                                    {/* Agent Tool Calls */}
                                    {orchestrationLog.agent_tool_calls.length > 0 && (
                                        <div className="bg-gray-800/30 border border-gray-700/50 rounded-lg p-3">
                                            <h4 className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-2">
                                                Claude Agent Tool Calls
                                            </h4>
                                            <div className="space-y-1">
                                                {orchestrationLog.agent_tool_calls.map((call, i) => (
                                                    <div key={i} className="text-xs font-mono">
                                                        <div className="flex items-center">
                                                            <span className="text-green-400 mr-2">&gt;</span>
                                                            <span className="text-purple-300">[{call.server}]</span>
                                                            <span className="text-cyan-300 ml-1">{call.tool}</span>
                                                        </div>
                                                        {call.input_summary && (
                                                            <div className="text-gray-500 ml-5 truncate">{call.input_summary}</div>
                                                        )}
                                                    </div>
                                                ))}
                                            </div>
                                        </div>
                                    )}

                                    {/* Timeline */}
                                    <div className="bg-gray-800/30 border border-gray-700/50 rounded-lg p-3">
                                        <h4 className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-2">
                                            Orchestration Timeline
                                        </h4>
                                        <div className="space-y-2">
                                            {orchestrationLog.timeline.map((step, i) => (
                                                <div key={i} className="flex items-start space-x-2 text-sm">
                                                    <div className="flex-shrink-0 mt-0.5">
                                                        {stepIcons[step.step] || <ArrowRight className="h-4 w-4 text-gray-500" />}
                                                    </div>
                                                    <span className="text-gray-300">{step.detail}</span>
                                                </div>
                                            ))}
                                        </div>
                                    </div>

                                    {/* Method & Model */}
                                    <div className="flex items-center justify-between text-xs text-gray-500 px-1">
                                        <span>Method: <span className="text-gray-300 font-mono">{orchestrationLog.analysis_method}</span></span>
                                        {orchestrationLog.model_used && (
                                            <span>Model: <span className="text-gray-300 font-mono">{orchestrationLog.model_used}</span></span>
                                        )}
                                    </div>
                                </div>
                            )}

                            {/* Progress bar while waiting */}
                            {!orchestrationLog && !error && (
                                <div className="space-y-2">
                                    <div className="w-full bg-gray-800 rounded-full h-1.5">
                                        <div className="bg-blue-500 h-1.5 rounded-full animate-pulse" style={{ width: '60%' }}></div>
                                    </div>
                                    <p className="text-xs text-gray-500 text-center">
                                        Using {selectedPersona} perspective
                                    </p>
                                </div>
                            )}

                            {analysisComplete && (
                                <div className="bg-green-500/10 border border-green-500/30 rounded-lg p-3 flex items-center space-x-2">
                                    <CheckCircle className="h-4 w-4 text-green-400 flex-shrink-0" />
                                    <p className="text-sm text-green-300">
                                        Redirecting to detailed analysis dashboard...
                                    </p>
                                </div>
                            )}

                            {error && (
                                <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-3 flex items-center space-x-2">
                                    <AlertCircle className="h-4 w-4 text-red-400 flex-shrink-0" />
                                    <p className="text-sm text-red-300">{error}</p>
                                </div>
                            )}
                        </div>
                    )}
                </div>
            </div>
        </div>
    )
}
