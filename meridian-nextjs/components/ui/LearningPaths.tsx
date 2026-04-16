import React, { useState, useEffect, useCallback } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Progress } from '@/components/ui/progress';
import {
    BookOpen,
    Clock,
    Target,
    Play,
    CheckCircle,
    ArrowRight,
    Trophy,
    Star,
    Lightbulb,
    Users,
    TrendingUp,
    Sparkles,
    ExternalLink,
    Youtube,
    FileText,
    ChevronDown,
    ChevronRight,
    Globe,
    GraduationCap,
    Layers,
} from 'lucide-react';

interface LearningModule {
    id: string;
    title: string;
    type: 'conceptual' | 'hands_on' | 'knowledge_check' | 'project';
    description: string;
    estimated_time_minutes: number;
    resources: LearningResource[];
    learning_objectives: string[];
    assessment_criteria?: string[];
}

interface LearningResource {
    id: string;
    title: string;
    type: 'video' | 'article' | 'documentation' | 'interactive' | 'course' | 'tutorial';
    url: string;
    provider: string;
    estimated_time_minutes: number;
    difficulty_level: 'beginner' | 'intermediate' | 'advanced';
    rating?: number;
    description: string;
}

interface LearningPath {
    id: string;
    title: string;
    description: string;
    category: string;
    difficulty_level: 'beginner' | 'intermediate' | 'advanced';
    total_estimated_hours: number;
    learning_goals: string[];
    success_criteria: string[];
    modules: LearningModule[];
    prerequisites: string[];
    tags: string[];
    progress_percentage: number;
    progress_status: 'not_started' | 'in_progress' | 'completed' | 'paused';
}

interface LearningPathsProps {
    userId: string;
    repositoryName?: string; // Add repository context
    onPathSelect?: (pathId: string) => void;
}

const LearningPaths: React.FC<LearningPathsProps> = ({ userId, repositoryName, onPathSelect }) => {
    const [learningPaths, setLearningPaths] = useState<LearningPath[]>([]);
    const [loading, setLoading] = useState(true);
    const [generating, setGenerating] = useState(false);
    const [selectedPath, setSelectedPath] = useState<LearningPath | null>(null);
    const [activeTab, setActiveTab] = useState<'overview' | 'modules' | 'progress'>('overview');
    const [enriching, setEnriching] = useState<string | null>(null);
    const [startingModule, setStartingModule] = useState<string | null>(null);
    const [completedModules, setCompletedModules] = useState<Set<string>>(new Set());
    const [activeModuleId, setActiveModuleId] = useState<string | null>(null);
    const [expandedModules, setExpandedModules] = useState<Set<string>>(new Set());
    const [showAllResources, setShowAllResources] = useState<Set<string>>(new Set());

    const toggleModule = (moduleId: string) => {
        setExpandedModules(prev => {
            const next = new Set(prev);
            if (next.has(moduleId)) next.delete(moduleId);
            else next.add(moduleId);
            return next;
        });
    };

    const toggleShowAllResources = (moduleId: string) => {
        setShowAllResources(prev => {
            const next = new Set(prev);
            if (next.has(moduleId)) next.delete(moduleId);
            else next.add(moduleId);
            return next;
        });
    };

    const getResourceIcon = (resource: LearningResource) => {
        const url = resource.url || '';
        const type = resource.type;
        if (url.includes('youtube.com') || url.includes('youtu.be') || type === 'video')
            return <Youtube className="w-4 h-4 text-red-500 flex-shrink-0" />;
        if (type === 'course' || type === 'tutorial')
            return <GraduationCap className="w-4 h-4 text-purple-500 flex-shrink-0" />;
        if (type === 'documentation')
            return <FileText className="w-4 h-4 text-blue-500 flex-shrink-0" />;
        if (type === 'article')
            return <Globe className="w-4 h-4 text-cyan-500 flex-shrink-0" />;
        if (type === 'interactive')
            return <Layers className="w-4 h-4 text-orange-500 flex-shrink-0" />;
        return <BookOpen className="w-4 h-4 text-gray-400 flex-shrink-0" />;
    };

    const getResourceTypeBadgeColor = (type: string) => {
        switch (type) {
            case 'video': return 'bg-red-500/10 text-red-400 border-red-500/20';
            case 'article': return 'bg-cyan-500/10 text-cyan-400 border-cyan-500/20';
            case 'documentation': return 'bg-blue-500/10 text-blue-400 border-blue-500/20';
            case 'course': case 'tutorial': return 'bg-purple-500/10 text-purple-400 border-purple-500/20';
            case 'interactive': return 'bg-orange-500/10 text-orange-400 border-orange-500/20';
            default: return 'bg-gray-500/10 text-gray-400 border-gray-500/20';
        }
    };

    const fetchLearningPaths = useCallback(async () => {
        try {
            setLoading(true);
            // Use user-specific endpoint if available, otherwise fall back to demo
            const endpoint = repositoryName
                ? `/api/learning-paths/user/${userId}?repo=${encodeURIComponent(repositoryName)}`
                : `/api/learning-paths/user/${userId}`;

            let response = await fetch(endpoint);

            // If user-specific fails, fall back to demo data
            if (!response.ok) {
                console.log(`Repository-specific learning paths not found, using demo data`);
                response = await fetch(`/api/learning-paths/demo`);
            }

            if (response.ok) {
                const data = await response.json();
                setLearningPaths(data);
            }
        } catch (error) {
            console.error('Error fetching learning paths:', error);
            // Fall back to demo data on error
            try {
                const response = await fetch(`/api/learning-paths/demo`);
                if (response.ok) {
                    const data = await response.json();
                    setLearningPaths(data);
                }
            } catch (fallbackError) {
                console.error('Error fetching demo learning paths:', fallbackError);
            }
        } finally {
            setLoading(false);
        }
    }, [userId, repositoryName]);

    const generateNewPath = async () => {
        if (!repositoryName) {
            alert('Repository information is required to generate learning paths');
            return;
        }

        try {
            setGenerating(true);

            // First check if there are existing analyses for this repository
            const analysisHistoryResponse = await fetch(`/api/ai/analysis-history?repo=${encodeURIComponent(repositoryName)}`);

            let analysisId = null;
            if (analysisHistoryResponse.ok) {
                const analyses = await analysisHistoryResponse.json();
                if (analyses && analyses.length > 0) {
                    // Use the most recent analysis
                    analysisId = analyses[0].id;
                }
            }

            // If no analysis exists, we need to run one first
            if (!analysisId) {
                alert('No repository analysis found. Please run an AI analysis first on your repository from the Analytics tab.');
                return;
            }

            // Generate learning paths from existing analysis
            const learningPathResponse = await fetch(`/api/learning-paths/generate-from-analysis/${analysisId}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' }
            });

            if (learningPathResponse.ok) {
                const result = await learningPathResponse.json();
                console.log('Learning paths generated:', result);

                // Refresh learning paths
                await fetchLearningPaths();
                alert(`Successfully generated ${result.learning_paths?.length || 0} new learning paths!`);
            } else {
                const error = await learningPathResponse.json();
                throw new Error(error.details || 'Failed to generate learning paths');
            }
        } catch (error) {
            console.error('Error generating new path:', error);
            alert(`Failed to generate new learning paths: ${error instanceof Error ? error.message : 'Unknown error'}`);
        } finally {
            setGenerating(false);
        }
    };

    const enrichLearningPath = async (pathId: string) => {
        try {
            setEnriching(pathId);
            const response = await fetch(`/api/learning-paths/enrich/${pathId}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
            });

            if (response.ok) {
                const result = await response.json();
                if (result.status === 'success') {
                    alert(`Enriched with ${result.total_resources_added || 0} real resources!`);
                    await fetchLearningPaths();
                } else {
                    alert(result.message || 'Enrichment partially completed.');
                }
            } else {
                const err = await response.json();
                alert(`Failed to enrich: ${err.detail || 'Unknown error'}`);
            }
        } catch (error) {
            console.error('Error enriching learning path:', error);
            alert('Failed to enrich learning path. Check if the backend is running.');
        } finally {
            setEnriching(null);
        }
    };

    useEffect(() => {
        fetchLearningPaths();
    }, [fetchLearningPaths]);

    const getDifficultyColor = (level: string) => {
        switch (level) {
            case 'beginner': return 'bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-300';
            case 'intermediate': return 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-300';
            case 'advanced': return 'bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-300';
            default: return 'bg-gray-100 text-gray-800 dark:bg-gray-900 dark:text-gray-300';
        }
    };

    const getStatusColor = (status: string) => {
        switch (status) {
            case 'completed': return 'bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-300';
            case 'in_progress': return 'bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-300';
            case 'paused': return 'bg-orange-100 text-orange-800 dark:bg-orange-900 dark:text-orange-300';
            default: return 'bg-gray-100 text-gray-800 dark:bg-gray-900 dark:text-gray-300';
        }
    };

    const getModuleIcon = (type: string) => {
        switch (type) {
            case 'conceptual': return <Lightbulb className="w-4 h-4" />;
            case 'hands_on': return <Play className="w-4 h-4" />;
            case 'knowledge_check': return <CheckCircle className="w-4 h-4" />;
            case 'project': return <Target className="w-4 h-4" />;
            default: return <BookOpen className="w-4 h-4" />;
        }
    };

    const startLearningPath = async (pathId: string) => {
        try {
            const response = await fetch(`/api/learning-paths/${pathId}/start`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${localStorage.getItem('meridian_token')}`,
                },
            });

            if (response.ok) {
                const data = await response.json();
                if (data.current_module_id) {
                    setActiveModuleId(data.current_module_id);
                }
                await fetchLearningPaths();
                // Open the path detail view
                const path = learningPaths.find(p => p.id === pathId);
                if (path) {
                    setSelectedPath(path);
                    setActiveTab('modules');
                }
                if (onPathSelect) {
                    onPathSelect(pathId);
                }
            }
        } catch (error) {
            console.error('Error starting learning path:', error);
        }
    };

    const startModule = async (pathId: string, moduleId: string) => {
        try {
            setStartingModule(moduleId);
            const response = await fetch(`/api/learning-paths/${pathId}/modules/${moduleId}/start`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${localStorage.getItem('meridian_token')}`,
                },
            });

            if (response.ok) {
                const data = await response.json();
                setActiveModuleId(moduleId);
                // Open the first resource URL if available
                const mod = data.module;
                if (mod?.resources?.length > 0) {
                    const firstResource = mod.resources.find((r: any) => r.url && r.url !== '' && r.url !== 'https://example.com');
                    if (firstResource) {
                        window.open(firstResource.url, '_blank');
                    }
                }
            }
        } catch (error) {
            console.error('Error starting module:', error);
        } finally {
            setStartingModule(null);
        }
    };

    const completeModule = async (pathId: string, moduleId: string) => {
        try {
            const response = await fetch(`/api/learning-paths/${pathId}/modules/${moduleId}/complete`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${localStorage.getItem('meridian_token')}`,
                },
            });

            if (response.ok) {
                setCompletedModules(prev => new Set([...prev, moduleId]));
                await fetchLearningPaths();
            }
        } catch (error) {
            console.error('Error completing module:', error);
        }
    };

    if (loading) {
        return (
            <div className="flex items-center justify-center p-8">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-500"></div>
            </div>
        );
    }

    if (learningPaths.length === 0) {
        return (
            <Card>
                <CardContent className="p-8 text-center">
                    <BookOpen className="w-12 h-12 mx-auto mb-4 text-gray-400" />
                    <h3 className="text-lg font-semibold mb-2">No Learning Paths Yet</h3>
                    <p className="text-gray-600 dark:text-gray-400 mb-4">
                        Learning paths are automatically generated when you run an AI analysis.
                        {repositoryName ? ` Run an analysis on ${repositoryName} to get started.` : ''}
                    </p>
                    <div className="bg-blue-50 dark:bg-blue-900/20 rounded-lg p-3 mb-4 max-w-md mx-auto">
                        <p className="text-xs text-blue-700 dark:text-blue-300">
                            Learning paths include real YouTube tutorials and articles fetched via MCP servers during analysis.
                        </p>
                    </div>
                    <Button onClick={generateNewPath} disabled={generating || !repositoryName}>
                        <TrendingUp className="w-4 h-4 mr-2" />
                        {generating ? 'Generating...' : 'Regenerate Paths'}
                    </Button>
                </CardContent>
            </Card>
        );
    }

    if (selectedPath) {
        return (
            <div className="space-y-6">
                <div className="flex items-center justify-between">
                    <Button
                        variant="ghost"
                        onClick={() => setSelectedPath(null)}
                        className="mb-4"
                    >
                        ← Back to Learning Paths
                    </Button>
                    <div className="flex gap-2">
                        <Badge className={getDifficultyColor(selectedPath.difficulty_level)}>
                            {selectedPath.difficulty_level}
                        </Badge>
                        <Badge className={getStatusColor(selectedPath.progress_status)}>
                            {selectedPath.progress_status.replace('_', ' ')}
                        </Badge>
                    </div>
                </div>

                <Card>
                    <CardHeader>
                        <div className="flex justify-between items-start">
                            <div>
                                <CardTitle className="text-2xl mb-2">{selectedPath.title}</CardTitle>
                                <p className="text-gray-600 dark:text-gray-400">{selectedPath.description}</p>
                            </div>
                            <div className="text-right">
                                <div className="flex items-center gap-2 mb-2">
                                    <Clock className="w-4 h-4" />
                                    <span className="text-sm">{selectedPath.total_estimated_hours}h total</span>
                                </div>
                                <Progress value={selectedPath.progress_percentage} className="w-32" />
                            </div>
                        </div>
                    </CardHeader>
                </Card>

                <div className="flex gap-4 border-b">
                    {['overview', 'modules', 'progress'].map((tab) => (
                        <button
                            key={tab}
                            onClick={() => setActiveTab(tab as 'overview' | 'modules' | 'progress')}
                            className={`px-4 py-2 capitalize ${activeTab === tab
                                ? 'border-b-2 border-blue-500 text-blue-600'
                                : 'text-gray-600 hover:text-gray-800'
                                }`}
                        >
                            {tab}
                        </button>
                    ))}
                </div>

                {activeTab === 'overview' && (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                        <Card>
                            <CardHeader>
                                <CardTitle className="flex items-center gap-2">
                                    <Target className="w-5 h-5" />
                                    Learning Goals
                                </CardTitle>
                            </CardHeader>
                            <CardContent>
                                <ul className="space-y-2">
                                    {selectedPath.learning_goals.map((goal, index) => (
                                        <li key={index} className="flex items-start gap-2">
                                            <Star className="w-4 h-4 mt-0.5 text-yellow-500" />
                                            <span className="text-sm">{goal}</span>
                                        </li>
                                    ))}
                                </ul>
                            </CardContent>
                        </Card>

                        <Card>
                            <CardHeader>
                                <CardTitle className="flex items-center gap-2">
                                    <Trophy className="w-5 h-5" />
                                    Success Criteria
                                </CardTitle>
                            </CardHeader>
                            <CardContent>
                                <ul className="space-y-2">
                                    {selectedPath.success_criteria.map((criteria, index) => (
                                        <li key={index} className="flex items-start gap-2">
                                            <CheckCircle className="w-4 h-4 mt-0.5 text-green-500" />
                                            <span className="text-sm">{criteria}</span>
                                        </li>
                                    ))}
                                </ul>
                            </CardContent>
                        </Card>

                        {selectedPath.prerequisites.length > 0 && (
                            <Card>
                                <CardHeader>
                                    <CardTitle className="flex items-center gap-2">
                                        <BookOpen className="w-5 h-5" />
                                        Prerequisites
                                    </CardTitle>
                                </CardHeader>
                                <CardContent>
                                    <ul className="space-y-2">
                                        {selectedPath.prerequisites.map((prereq, index) => (
                                            <li key={index} className="flex items-start gap-2">
                                                <ArrowRight className="w-4 h-4 mt-0.5 text-blue-500" />
                                                <span className="text-sm">{prereq}</span>
                                            </li>
                                        ))}
                                    </ul>
                                </CardContent>
                            </Card>
                        )}

                        <Card>
                            <CardHeader>
                                <CardTitle className="flex items-center gap-2">
                                    <Users className="w-5 h-5" />
                                    Tags
                                </CardTitle>
                            </CardHeader>
                            <CardContent>
                                <div className="flex flex-wrap gap-2">
                                    {selectedPath.tags.map((tag, index) => (
                                        <Badge key={index} variant="outline">
                                            {tag}
                                        </Badge>
                                    ))}
                                </div>
                            </CardContent>
                        </Card>
                    </div>
                )}

                {activeTab === 'modules' && (
                    <div className="relative">
                        {/* Module progress summary bar */}
                        <div className="flex items-center gap-3 mb-6 p-3 rounded-lg bg-gray-50 dark:bg-gray-800/50 border border-gray-200 dark:border-gray-700">
                            <Layers className="w-5 h-5 text-blue-500" />
                            <div className="flex-1">
                                <div className="flex justify-between text-sm mb-1">
                                    <span className="font-medium">{completedModules.size} of {selectedPath.modules.length} modules completed</span>
                                    <span className="text-gray-500">{selectedPath.modules.length > 0 ? Math.round((completedModules.size / selectedPath.modules.length) * 100) : 0}%</span>
                                </div>
                                <Progress value={selectedPath.modules.length > 0 ? (completedModules.size / selectedPath.modules.length) * 100 : 0} className="h-2" />
                            </div>
                        </div>

                        {/* Timeline connector */}
                        <div className="space-y-0">
                            {selectedPath.modules.map((module, index) => {
                                const isExpanded = expandedModules.has(module.id);
                                const isCompleted = completedModules.has(module.id);
                                const isActive = activeModuleId === module.id;
                                const isLast = index === selectedPath.modules.length - 1;
                                const moduleHours = module.estimated_time_minutes ? Math.round(module.estimated_time_minutes / 60) : (module as any).estimated_hours || 1;
                                const resourceCount = module.resources?.length || 0;
                                const realResources = module.resources?.filter((r: LearningResource) => r.url && r.url !== '' && r.url !== 'https://example.com') || [];
                                const visibleResources = showAllResources.has(module.id) ? module.resources : module.resources?.slice(0, 4);

                                return (
                                    <div key={module.id} className="relative flex gap-4">
                                        {/* Timeline line + node */}
                                        <div className="flex flex-col items-center flex-shrink-0 w-10">
                                            <div className={`
                                                w-10 h-10 rounded-full flex items-center justify-center text-sm font-bold z-10
                                                transition-all duration-300 border-2
                                                ${isCompleted
                                                    ? 'bg-green-500 border-green-400 text-white shadow-lg shadow-green-500/25'
                                                    : isActive
                                                        ? 'bg-blue-500 border-blue-400 text-white shadow-lg shadow-blue-500/25 ring-4 ring-blue-500/20'
                                                        : 'bg-gray-100 dark:bg-gray-800 border-gray-300 dark:border-gray-600 text-gray-500 dark:text-gray-400'
                                                }
                                            `}>
                                                {isCompleted ? (
                                                    <CheckCircle className="w-5 h-5" />
                                                ) : (
                                                    index + 1
                                                )}
                                            </div>
                                            {!isLast && (
                                                <div className={`w-0.5 flex-1 min-h-[16px] transition-colors duration-300 ${isCompleted ? 'bg-green-400' : 'bg-gray-200 dark:bg-gray-700'}`} />
                                            )}
                                        </div>

                                        {/* Module card */}
                                        <div className={`
                                            flex-1 mb-4 rounded-xl border transition-all duration-300
                                            ${isActive
                                                ? 'border-blue-500/50 bg-blue-50/50 dark:bg-blue-950/20 shadow-lg shadow-blue-500/5'
                                                : isCompleted
                                                    ? 'border-green-500/30 bg-green-50/30 dark:bg-green-950/10'
                                                    : 'border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 hover:border-gray-300 dark:hover:border-gray-600 hover:shadow-md'
                                            }
                                        `}>
                                            {/* Collapsed header — always visible */}
                                            <button
                                                onClick={() => toggleModule(module.id)}
                                                className="w-full text-left p-4 flex items-center gap-3 group"
                                            >
                                                <div className="flex-1 min-w-0">
                                                    <div className="flex items-center gap-2 mb-1">
                                                        <h3 className="font-semibold text-base truncate">{module.title}</h3>
                                                        {isCompleted && <Badge className="bg-green-100 text-green-700 dark:bg-green-900/50 dark:text-green-300 text-xs">Done</Badge>}
                                                        {isActive && !isCompleted && <Badge className="bg-blue-100 text-blue-700 dark:bg-blue-900/50 dark:text-blue-300 text-xs animate-pulse">In Progress</Badge>}
                                                    </div>
                                                    <div className="flex items-center gap-3 text-xs text-gray-500 dark:text-gray-400">
                                                        <span className="flex items-center gap-1">
                                                            <Clock className="w-3 h-3" />
                                                            {moduleHours}h
                                                        </span>
                                                        <span className="flex items-center gap-1">
                                                            <BookOpen className="w-3 h-3" />
                                                            {resourceCount} resources
                                                        </span>
                                                        {realResources.length > 0 && (
                                                            <span className="flex items-center gap-1 text-green-600 dark:text-green-400">
                                                                <ExternalLink className="w-3 h-3" />
                                                                {realResources.length} linked
                                                            </span>
                                                        )}
                                                        {module.learning_objectives?.length > 0 && (
                                                            <span className="flex items-center gap-1">
                                                                <Target className="w-3 h-3" />
                                                                {module.learning_objectives.length} objectives
                                                            </span>
                                                        )}
                                                    </div>
                                                </div>
                                                <div className="flex items-center gap-2 flex-shrink-0">
                                                    {!isCompleted && !isActive && (
                                                        <Button
                                                            size="sm"
                                                            variant="ghost"
                                                            className="opacity-0 group-hover:opacity-100 transition-opacity text-xs h-7 px-2"
                                                            onClick={(e) => { e.stopPropagation(); startModule(selectedPath.id, module.id); }}
                                                            disabled={startingModule === module.id}
                                                        >
                                                            <Play className="w-3 h-3 mr-1" /> Start
                                                        </Button>
                                                    )}
                                                    {isExpanded ? (
                                                        <ChevronDown className="w-5 h-5 text-gray-400 transition-transform" />
                                                    ) : (
                                                        <ChevronRight className="w-5 h-5 text-gray-400 transition-transform" />
                                                    )}
                                                </div>
                                            </button>

                                            {/* Expanded content */}
                                            {isExpanded && (
                                                <div className="px-4 pb-4 space-y-5 border-t border-gray-100 dark:border-gray-800 pt-4">
                                                    {/* Description */}
                                                    <p className="text-sm text-gray-600 dark:text-gray-400 leading-relaxed">{module.description}</p>

                                                    {/* Learning Objectives */}
                                                    {module.learning_objectives?.length > 0 && (
                                                        <div>
                                                            <h4 className="text-xs font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-2 flex items-center gap-1.5">
                                                                <Target className="w-3.5 h-3.5" />
                                                                Learning Objectives
                                                            </h4>
                                                            <ul className="grid grid-cols-1 md:grid-cols-2 gap-2">
                                                                {module.learning_objectives.map((objective, idx) => (
                                                                    <li key={idx} className="flex items-start gap-2 text-sm p-2 rounded-lg bg-gray-50 dark:bg-gray-800/50">
                                                                        <div className="w-5 h-5 rounded-full bg-blue-100 dark:bg-blue-900/50 flex items-center justify-center flex-shrink-0 mt-0.5">
                                                                            <span className="text-xs font-bold text-blue-600 dark:text-blue-400">{idx + 1}</span>
                                                                        </div>
                                                                        <span className="text-gray-700 dark:text-gray-300">{objective}</span>
                                                                    </li>
                                                                ))}
                                                            </ul>
                                                        </div>
                                                    )}

                                                    {/* Resources */}
                                                    {resourceCount > 0 && (
                                                        <div>
                                                            <h4 className="text-xs font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-3 flex items-center gap-1.5">
                                                                <BookOpen className="w-3.5 h-3.5" />
                                                                Resources ({resourceCount})
                                                            </h4>
                                                            <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                                                                {visibleResources?.map((resource: LearningResource) => {
                                                                    const isReal = resource.url && resource.url !== '' && resource.url !== 'https://example.com';
                                                                    const isPending = (resource as any).provider === 'pending_enrichment' || (resource as any).source === 'pending_enrichment' || (!resource.url || resource.url === '');

                                                                    return (
                                                                        <div
                                                                            key={resource.id}
                                                                            className={`
                                                                                group/res rounded-lg border p-3 transition-all duration-200
                                                                                ${isPending
                                                                                    ? 'border-dashed border-gray-300 dark:border-gray-600 bg-gray-50/50 dark:bg-gray-800/30'
                                                                                    : isReal
                                                                                        ? 'border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/50 hover:border-blue-300 dark:hover:border-blue-600 hover:shadow-sm cursor-pointer'
                                                                                        : 'border-gray-200 dark:border-gray-700'
                                                                                }
                                                                            `}
                                                                            onClick={() => isReal && window.open(resource.url, '_blank')}
                                                                        >
                                                                            <div className="flex items-start gap-3">
                                                                                {/* Icon */}
                                                                                <div className={`
                                                                                    w-9 h-9 rounded-lg flex items-center justify-center flex-shrink-0
                                                                                    ${resource.type === 'video' ? 'bg-red-100 dark:bg-red-900/30' :
                                                                                      resource.type === 'article' ? 'bg-cyan-100 dark:bg-cyan-900/30' :
                                                                                      resource.type === 'documentation' ? 'bg-blue-100 dark:bg-blue-900/30' :
                                                                                      resource.type === 'course' || resource.type === 'tutorial' ? 'bg-purple-100 dark:bg-purple-900/30' :
                                                                                      'bg-gray-100 dark:bg-gray-800'}
                                                                                `}>
                                                                                    {getResourceIcon(resource)}
                                                                                </div>

                                                                                {/* Content */}
                                                                                <div className="flex-1 min-w-0">
                                                                                    <div className="flex items-center gap-2 mb-0.5">
                                                                                        {isReal ? (
                                                                                            <span className="font-medium text-sm text-blue-600 dark:text-blue-400 group-hover/res:text-blue-500 truncate">
                                                                                                {resource.title}
                                                                                            </span>
                                                                                        ) : (
                                                                                            <span className="font-medium text-sm text-gray-700 dark:text-gray-300 truncate">{resource.title}</span>
                                                                                        )}
                                                                                        {isReal && <ExternalLink className="w-3 h-3 text-gray-400 flex-shrink-0 opacity-0 group-hover/res:opacity-100 transition-opacity" />}
                                                                                    </div>
                                                                                    {resource.description && (
                                                                                        <p className="text-xs text-gray-500 dark:text-gray-400 line-clamp-1 mb-1.5">{resource.description}</p>
                                                                                    )}
                                                                                    <div className="flex items-center gap-2 flex-wrap">
                                                                                        <span className={`text-[10px] px-1.5 py-0.5 rounded-full border font-medium ${getResourceTypeBadgeColor(resource.type)}`}>
                                                                                            {resource.type}
                                                                                        </span>
                                                                                        {resource.estimated_time_minutes > 0 && (
                                                                                            <span className="text-[10px] text-gray-400 flex items-center gap-0.5">
                                                                                                <Clock className="w-2.5 h-2.5" />
                                                                                                {resource.estimated_time_minutes}min
                                                                                            </span>
                                                                                        )}
                                                                                        {resource.difficulty_level && (
                                                                                            <span className={`text-[10px] px-1.5 py-0.5 rounded-full ${getDifficultyColor(resource.difficulty_level)}`}>
                                                                                                {resource.difficulty_level}
                                                                                            </span>
                                                                                        )}
                                                                                        {isPending && (
                                                                                            <span className="text-[10px] bg-yellow-600/20 text-yellow-500 px-1.5 py-0.5 rounded-full">
                                                                                                awaiting enrichment
                                                                                            </span>
                                                                                        )}
                                                                                    </div>
                                                                                </div>
                                                                            </div>
                                                                        </div>
                                                                    );
                                                                })}
                                                            </div>
                                                            {resourceCount > 4 && (
                                                                <button
                                                                    onClick={() => toggleShowAllResources(module.id)}
                                                                    className="mt-2 text-xs text-blue-500 hover:text-blue-400 flex items-center gap-1 mx-auto"
                                                                >
                                                                    {showAllResources.has(module.id) ? (
                                                                        <>Show less <ChevronDown className="w-3 h-3 rotate-180" /></>
                                                                    ) : (
                                                                        <>Show {resourceCount - 4} more <ChevronDown className="w-3 h-3" /></>
                                                                    )}
                                                                </button>
                                                            )}
                                                        </div>
                                                    )}

                                                    {/* Action buttons */}
                                                    <div className="flex items-center justify-between pt-2 border-t border-gray-100 dark:border-gray-800">
                                                        <div className="text-xs text-gray-400">
                                                            {realResources.length > 0
                                                                ? `${realResources.length} resource${realResources.length > 1 ? 's' : ''} with live links`
                                                                : 'No linked resources yet'}
                                                        </div>
                                                        <div className="flex gap-2">
                                                            {isCompleted ? (
                                                                <div className="flex items-center gap-1.5 text-green-600 dark:text-green-400 text-sm font-medium">
                                                                    <CheckCircle className="w-4 h-4" />
                                                                    Completed
                                                                </div>
                                                            ) : (
                                                                <>
                                                                    {isActive && (
                                                                        <Button
                                                                            size="sm"
                                                                            variant="outline"
                                                                            onClick={() => completeModule(selectedPath.id, module.id)}
                                                                            className="text-green-600 border-green-500/30 hover:bg-green-50 dark:hover:bg-green-950/30 h-8 text-xs"
                                                                        >
                                                                            <CheckCircle className="w-3.5 h-3.5 mr-1.5" />
                                                                            Mark Complete
                                                                        </Button>
                                                                    )}
                                                                    <Button
                                                                        size="sm"
                                                                        onClick={() => startModule(selectedPath.id, module.id)}
                                                                        disabled={startingModule === module.id}
                                                                        className="h-8 text-xs"
                                                                    >
                                                                        {startingModule === module.id ? (
                                                                            <div className="animate-spin w-3.5 h-3.5 mr-1.5 border-2 border-white border-t-transparent rounded-full" />
                                                                        ) : (
                                                                            <Play className="w-3.5 h-3.5 mr-1.5" />
                                                                        )}
                                                                        {isActive ? 'Continue' : 'Start Module'}
                                                                    </Button>
                                                                </>
                                                            )}
                                                        </div>
                                                    </div>
                                                </div>
                                            )}
                                        </div>
                                    </div>
                                );
                            })}
                        </div>
                    </div>
                )}

                {activeTab === 'progress' && (
                    <Card>
                        <CardHeader>
                            <CardTitle>Progress Overview</CardTitle>
                        </CardHeader>
                        <CardContent>
                            <div className="space-y-6">
                                <div>
                                    <div className="flex justify-between items-center mb-2">
                                        <span className="text-sm font-medium">Overall Progress</span>
                                        <span className="text-sm text-gray-600">{selectedPath.progress_percentage.toFixed(0)}%</span>
                                    </div>
                                    <Progress value={selectedPath.progress_percentage} />
                                </div>

                                <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                                    <div className="text-center p-4 border rounded">
                                        <div className="text-2xl font-bold text-blue-600">{selectedPath.modules.length}</div>
                                        <div className="text-sm text-gray-600">Total Modules</div>
                                    </div>
                                    <div className="text-center p-4 border rounded">
                                        <div className="text-2xl font-bold text-green-600">
                                            {Math.round(selectedPath.modules.length * selectedPath.progress_percentage / 100)}
                                        </div>
                                        <div className="text-sm text-gray-600">Completed</div>
                                    </div>
                                    <div className="text-center p-4 border rounded">
                                        <div className="text-2xl font-bold text-orange-600">{selectedPath.total_estimated_hours}h</div>
                                        <div className="text-sm text-gray-600">Total Time</div>
                                    </div>
                                    <div className="text-center p-4 border rounded">
                                        <div className="text-2xl font-bold text-purple-600">
                                            {Math.round(selectedPath.total_estimated_hours * selectedPath.progress_percentage / 100)}h
                                        </div>
                                        <div className="text-sm text-gray-600">Time Spent</div>
                                    </div>
                                </div>
                            </div>
                        </CardContent>
                    </Card>
                )}
            </div>
        );
    }

    return (
        <div className="space-y-6">
            <div className="flex items-center justify-between">
                <div>
                    <h2 className="text-2xl font-bold">Learning Paths</h2>
                    <p className="text-gray-600 dark:text-gray-400">
                        {repositoryName
                            ? `Personalized learning journeys for ${repositoryName}`
                            : 'Personalized learning journeys based on your AI analysis'
                        }
                    </p>
                </div>
                <Button onClick={generateNewPath} disabled={generating || !repositoryName}>
                    <TrendingUp className="w-4 h-4 mr-2" />
                    {generating ? 'Generating...' : 'Regenerate Paths'}
                </Button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                {learningPaths.map((path) => (
                    <Card key={path.id} className="hover:shadow-lg transition-shadow cursor-pointer">
                        <CardHeader>
                            <div className="flex items-start justify-between">
                                <div>
                                    <CardTitle className="text-lg mb-2">{path.title}</CardTitle>
                                    <Badge className={getDifficultyColor(path.difficulty_level)}>
                                        {path.difficulty_level}
                                    </Badge>
                                </div>
                                <Badge className={getStatusColor(path.progress_status)}>
                                    {path.progress_status.replace('_', ' ')}
                                </Badge>
                            </div>
                        </CardHeader>
                        <CardContent>
                            <p className="text-gray-600 dark:text-gray-400 mb-4 line-clamp-2">
                                {path.description}
                            </p>

                            <div className="space-y-3 mb-4">
                                <div className="flex items-center justify-between text-sm">
                                    <span className="flex items-center gap-1">
                                        <Clock className="w-4 h-4" />
                                        {path.total_estimated_hours}h
                                    </span>
                                    <span className="flex items-center gap-1">
                                        <BookOpen className="w-4 h-4" />
                                        {path.modules.length} modules
                                    </span>
                                </div>

                                <div>
                                    <div className="flex justify-between items-center mb-1">
                                        <span className="text-xs font-medium">Progress</span>
                                        <span className="text-xs text-gray-600">{path.progress_percentage.toFixed(0)}%</span>
                                    </div>
                                    <Progress value={path.progress_percentage} className="h-2" />
                                </div>

                                <div className="flex flex-wrap gap-1">
                                    {path.tags.slice(0, 3).map((tag, index) => (
                                        <Badge key={index} variant="outline" className="text-xs">
                                            {tag}
                                        </Badge>
                                    ))}
                                    {path.tags.length > 3 && (
                                        <Badge variant="outline" className="text-xs">
                                            +{path.tags.length - 3}
                                        </Badge>
                                    )}
                                </div>
                            </div>

                            <div className="flex gap-2">
                                <Button
                                    size="sm"
                                    className="flex-1"
                                    onClick={() => setSelectedPath(path)}
                                >
                                    View Details
                                </Button>
                                <Button
                                    size="sm"
                                    variant="ghost"
                                    onClick={() => enrichLearningPath(path.id)}
                                    disabled={enriching === path.id}
                                    title="Re-enrich with fresh YouTube & article content"
                                    className="text-gray-400 hover:text-purple-400"
                                >
                                    {enriching === path.id ? (
                                        <div className="animate-spin w-4 h-4 border-2 border-purple-500 border-t-transparent rounded-full" />
                                    ) : (
                                        <Sparkles className="w-4 h-4" />
                                    )}
                                </Button>
                                {path.progress_status === 'not_started' ? (
                                    <Button
                                        size="sm"
                                        variant="outline"
                                        onClick={() => startLearningPath(path.id)}
                                    >
                                        <Play className="w-4 h-4" />
                                    </Button>
                                ) : (
                                    <Button
                                        size="sm"
                                        variant="outline"
                                        onClick={() => setSelectedPath(path)}
                                    >
                                        <ArrowRight className="w-4 h-4" />
                                    </Button>
                                )}
                            </div>
                        </CardContent>
                    </Card>
                ))}
            </div>
        </div>
    );
};

export default LearningPaths;
