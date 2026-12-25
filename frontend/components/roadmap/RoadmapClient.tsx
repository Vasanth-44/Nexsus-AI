"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { motion } from "framer-motion";
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Circle,
  Clock,
  FolderKanban,
  ListChecks,
  Map,
  Plus,
  Sparkles,
  Target,
  Trash2,
  TriangleAlert
} from "lucide-react";
import {
  deleteRoadmap,
  generateStructuredRoadmap,
  listRoadmaps,
  toggleRoadmapMilestone,
  updateProject
} from "@/lib/api";
import type { StructuredRoadmap } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { Spinner } from "@/components/ui/Spinner";
import { useToast } from "@/components/ui/Toast";
import { requestProgressRefresh } from "@/hooks/useProgress";
import { useUserId } from "@/hooks/useUserId";
import { cn } from "@/lib/utils";

export function RoadmapClient() {
  const { userId } = useUserId();
  const { showToast } = useToast();

  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [goal, setGoal] = useState("");
  const [skillsInput, setSkillsInput] = useState("");
  const [experience, setExperience] = useState("");
  const [availableTime, setAvailableTime] = useState("");
  const [duration, setDuration] = useState("");

  const [roadmaps, setRoadmaps] = useState<StructuredRoadmap[]>([]);
  const [activeRoadmap, setActiveRoadmap] = useState<StructuredRoadmap | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [togglingId, setTogglingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadSavedRoadmaps = useCallback(async () => {
    setLoadingList(true);
    try {
      const items = await listRoadmaps();
      setRoadmaps(items);
      if (items.length > 0) {
        setActiveRoadmap((current) => {
          if (current?.id) {
            return items.find((item) => item.id === current.id) ?? items[0];
          }
          return items[0];
        });
      } else {
        setActiveRoadmap(null);
      }
    } catch {
      setRoadmaps([]);
    } finally {
      setLoadingList(false);
    }
  }, []);

  useEffect(() => {
    void loadSavedRoadmaps();
  }, [loadSavedRoadmaps]);

  const parsedSkills = useMemo(
    () =>
      skillsInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    [skillsInput]
  );

  const handleGenerate = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!goal.trim() || generating) {
      return;
    }

    setGenerating(true);
    setError(null);

    try {
      const created = await generateStructuredRoadmap({
        goal: goal.trim(),
        skills: parsedSkills,
        experience: experience.trim() || "Beginner",
        available_time: availableTime.trim() || "10 hours/week",
        duration: duration.trim() || "8 weeks"
      });

      setRoadmaps((prev) => [created, ...prev]);
      setActiveRoadmap(created);
      showToast({
        title: "Structured roadmap generated",
        description: `Created roadmap for ${created.goal}.`,
        type: "success"
      });
    } catch (genError) {
      const message =
        genError instanceof Error ? genError.message : "Failed to generate roadmap.";
      setError(message);
      showToast({
        title: "Roadmap generation failed",
        description: message,
        type: "error"
      });
    } finally {
      setGenerating(false);
    }
  };

  const handleToggleMilestone = async (milestoneId: string, currentCompleted: boolean) => {
    if (!activeRoadmap?.id || togglingId) {
      return;
    }

    setTogglingId(milestoneId);
    try {
      const updated = await toggleRoadmapMilestone(
        activeRoadmap.id,
        milestoneId,
        !currentCompleted,
        true
      );
      setActiveRoadmap(updated);
      setRoadmaps((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
      requestProgressRefresh();
      showToast({
        title: !currentCompleted ? "Milestone completed" : "Milestone reopened",
        description: "Synced with your progress dashboard.",
        type: "success"
      });
    } catch (toggleError) {
      showToast({
        title: "Update failed",
        description: toggleError instanceof Error ? toggleError.message : "Unable to update milestone.",
        type: "error"
      });
    } finally {
      setTogglingId(null);
    }
  };

  const handleTrackProject = async (projectName: string) => {
    try {
      await updateProject(userId, projectName, 0, "not_started");
      requestProgressRefresh();
      showToast({
        title: "Project added to Progress",
        description: `${projectName} is now tracked on your Progress page.`,
        type: "success"
      });
    } catch (trackError) {
      showToast({
        title: "Unable to track project",
        description: trackError instanceof Error ? trackError.message : "Backend request failed.",
        type: "error"
      });
    }
  };

  const handleDeleteRoadmap = async (roadmapId: string) => {
    try {
      await deleteRoadmap(roadmapId);
      const remaining = roadmaps.filter((item) => item.id !== roadmapId);
      setRoadmaps(remaining);
      if (activeRoadmap?.id === roadmapId) {
        setActiveRoadmap(remaining[0] ?? null);
      }
      showToast({
        title: "Roadmap deleted",
        type: "success"
      });
    } catch (delError) {
      showToast({
        title: "Delete failed",
        description: delError instanceof Error ? delError.message : "Unable to delete roadmap.",
        type: "error"
      });
    }
  };

  const milestoneStats = useMemo(() => {
    if (!activeRoadmap?.phases) {
      return { total: 0, completed: 0, percent: 0 };
    }
    const all = activeRoadmap.phases.flatMap((phase) => phase.milestones);
    const completed = all.filter((m) => m.completed).length;
    const total = all.length;
    return {
      total,
      completed,
      percent: total > 0 ? Math.round((completed / total) * 100) : 0
    };
  }, [activeRoadmap]);

  return (
    <div className="space-y-6">
      <motion.section
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.24 }}
        className="rounded-lg border border-border/70 bg-panel/[0.68] p-5 backdrop-blur-xl sm:p-6"
      >
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-4">
            <div className="grid size-12 shrink-0 place-items-center rounded-lg bg-accent text-accent-foreground">
              <Map className="size-6" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-2xl font-semibold text-foreground sm:text-3xl">Structured AI Roadmap</h2>
              <p className="mt-2 max-w-2xl text-muted-foreground">
                Build a milestone-driven roadmap tailored to your goal, current skills, study schedule, and timeline — synced directly to Progress.
              </p>
            </div>
          </div>
        </div>
      </motion.section>

      <div className="grid gap-6 xl:grid-cols-[24rem_minmax(0,1fr)]">
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <h3 className="font-semibold text-foreground">Roadmap Builder</h3>
              <p className="mt-1 text-xs text-muted-foreground">Step {step} of 3</p>
              <div className="mt-3 grid grid-cols-3 gap-1.5">
                {([1, 2, 3] as const).map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => setStep(s)}
                    className={cn(
                      "h-1.5 rounded-full transition",
                      step >= s ? "bg-accent" : "bg-muted"
                    )}
                    aria-label={`Step ${s}`}
                  />
                ))}
              </div>
            </CardHeader>
            <CardBody>
              <form className="space-y-4" onSubmit={handleGenerate}>
                {step === 1 ? (
                  <div className="space-y-4">
                    <div>
                      <label htmlFor="rm-goal" className="text-sm font-medium text-foreground">
                        1. Career Goal
                      </label>
                      <input
                        id="rm-goal"
                        value={goal}
                        onChange={(e) => setGoal(e.target.value)}
                        placeholder="e.g. Senior GenAI Engineer"
                        className="mt-2 h-11 w-full rounded-lg border border-border bg-background/70 px-3 text-sm text-foreground outline-none placeholder:text-muted-foreground"
                        required
                      />
                    </div>
                    <Button
                      type="button"
                      className="w-full"
                      disabled={!goal.trim()}
                      onClick={() => setStep(2)}
                      icon={<ArrowRight className="size-4" aria-hidden="true" />}
                    >
                      Next: Skills & Experience
                    </Button>
                  </div>
                ) : null}

                {step === 2 ? (
                  <div className="space-y-4">
                    <div>
                      <label htmlFor="rm-skills" className="text-sm font-medium text-foreground">
                        2. Current Skills (comma-separated)
                      </label>
                      <input
                        id="rm-skills"
                        value={skillsInput}
                        onChange={(e) => setSkillsInput(e.target.value)}
                        placeholder="Python, FastAPI, SQL, Git"
                        className="mt-2 h-11 w-full rounded-lg border border-border bg-background/70 px-3 text-sm text-foreground outline-none placeholder:text-muted-foreground"
                      />
                    </div>
                    <div>
                      <label htmlFor="rm-exp" className="text-sm font-medium text-foreground">
                        Experience Level
                      </label>
                      <input
                        id="rm-exp"
                        value={experience}
                        onChange={(e) => setExperience(e.target.value)}
                        placeholder="e.g. 1 year backend development"
                        className="mt-2 h-11 w-full rounded-lg border border-border bg-background/70 px-3 text-sm text-foreground outline-none placeholder:text-muted-foreground"
                      />
                    </div>
                    <div className="flex gap-2">
                      <Button type="button" variant="secondary" className="flex-1" onClick={() => setStep(1)}>
                        Back
                      </Button>
                      <Button
                        type="button"
                        className="flex-1"
                        onClick={() => setStep(3)}
                        icon={<ArrowRight className="size-4" aria-hidden="true" />}
                      >
                        Next: Schedule
                      </Button>
                    </div>
                  </div>
                ) : null}

                {step === 3 ? (
                  <div className="space-y-4">
                    <div>
                      <label htmlFor="rm-time" className="text-sm font-medium text-foreground">
                        3. Available Study Time
                      </label>
                      <input
                        id="rm-time"
                        value={availableTime}
                        onChange={(e) => setAvailableTime(e.target.value)}
                        placeholder="e.g. 12 hours/week"
                        className="mt-2 h-11 w-full rounded-lg border border-border bg-background/70 px-3 text-sm text-foreground outline-none placeholder:text-muted-foreground"
                      />
                    </div>
                    <div>
                      <label htmlFor="rm-duration" className="text-sm font-medium text-foreground">
                        Target Completion Duration
                      </label>
                      <input
                        id="rm-duration"
                        value={duration}
                        onChange={(e) => setDuration(e.target.value)}
                        placeholder="e.g. 12 weeks"
                        className="mt-2 h-11 w-full rounded-lg border border-border bg-background/70 px-3 text-sm text-foreground outline-none placeholder:text-muted-foreground"
                      />
                    </div>
                    <div className="flex gap-2">
                      <Button type="button" variant="secondary" onClick={() => setStep(2)}>
                        Back
                      </Button>
                      <Button
                        type="submit"
                        className="flex-1"
                        disabled={generating || !goal.trim()}
                        icon={<Sparkles className="size-4" aria-hidden="true" />}
                      >
                        {generating ? "Generating..." : "Generate Roadmap"}
                      </Button>
                    </div>
                  </div>
                ) : null}
              </form>
            </CardBody>
          </Card>

          <Card>
            <CardHeader>
              <h3 className="font-semibold text-foreground">Saved Roadmaps</h3>
            </CardHeader>
            <CardBody>
              {loadingList ? (
                <Spinner label="Loading roadmaps" />
              ) : roadmaps.length === 0 ? (
                <p className="text-sm text-muted-foreground">No saved roadmaps yet.</p>
              ) : (
                <div className="space-y-2">
                  {roadmaps.map((item) => (
                    <div
                      key={item.id ?? item.goal}
                      className={cn(
                        "flex items-center justify-between gap-2 rounded-lg border p-3 transition",
                        activeRoadmap?.id === item.id
                          ? "border-accent/60 bg-accent/[0.10]"
                          : "border-border bg-muted/35"
                      )}
                    >
                      <button
                        type="button"
                        onClick={() => setActiveRoadmap(item)}
                        className="min-w-0 flex-1 text-left"
                      >
                        <p className="truncate text-sm font-medium text-foreground">{item.goal}</p>
                        <p className="mt-0.5 text-xs text-muted-foreground">{item.current_level}</p>
                      </button>
                      {item.id ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          className="size-8 p-0 text-muted-foreground hover:text-danger"
                          onClick={() => void handleDeleteRoadmap(item.id!)}
                          aria-label={`Delete ${item.goal}`}
                        >
                          <Trash2 className="size-4" aria-hidden="true" />
                        </Button>
                      ) : null}
                    </div>
                  ))}
                </div>
              )}
            </CardBody>
          </Card>
        </div>

        <div className="space-y-6">
          {error ? (
            <div className="rounded-lg border border-danger/30 bg-danger/[0.08] p-4 text-sm text-danger">
              {error}
            </div>
          ) : null}

          {generating ? (
            <Card>
              <CardBody className="flex min-h-[24rem] items-center justify-center">
                <Spinner label="Analyzing skill gaps and building your structured roadmap" />
              </CardBody>
            </Card>
          ) : activeRoadmap ? (
            <>
              <Card className="border-accent/35">
                <CardBody className="space-y-4">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <span className="inline-flex items-center gap-1.5 rounded-full border border-accent/35 bg-accent/[0.12] px-3 py-1 text-xs font-medium text-accent">
                        <Target className="size-3.5" aria-hidden="true" />
                        Level: {activeRoadmap.current_level}
                      </span>
                      <h3 className="mt-2 text-2xl font-semibold text-foreground">{activeRoadmap.goal}</h3>
                    </div>
                    <div className="text-sm text-muted-foreground">
                      {milestoneStats.completed} / {milestoneStats.total} milestones completed
                    </div>
                  </div>
                  <ProgressBar
                    label="Roadmap Completion"
                    value={milestoneStats.percent}
                    tone={milestoneStats.percent >= 100 ? "success" : "accent"}
                  />
                </CardBody>
              </Card>

              <Card>
                <CardHeader>
                  <div className="flex items-center gap-2">
                    <TriangleAlert className="size-5 text-warning" aria-hidden="true" />
                    <h3 className="font-semibold text-foreground">Identified Skill Gaps</h3>
                  </div>
                </CardHeader>
                <CardBody>
                  <div className="flex flex-wrap gap-2">
                    {activeRoadmap.skill_gaps.length > 0 ? (
                      activeRoadmap.skill_gaps.map((gap) => (
                        <span
                          key={gap}
                          className="rounded-lg border border-warning/35 bg-warning/[0.10] px-3 py-1.5 text-sm text-foreground"
                        >
                          {gap}
                        </span>
                      ))
                    ) : (
                      <p className="text-sm text-muted-foreground">No skill gaps identified.</p>
                    )}
                  </div>
                </CardBody>
              </Card>

              <div className="space-y-4">
                {activeRoadmap.phases.map((phase, idx) => (
                  <Card key={phase.id}>
                    <CardHeader>
                      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                        <div>
                          <p className="text-xs font-semibold uppercase tracking-wide text-accent">
                            Phase {idx + 1}
                          </p>
                          <h4 className="text-lg font-semibold text-foreground">{phase.title}</h4>
                        </div>
                        {phase.duration ? (
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-muted/50 px-3 py-1 text-xs text-muted-foreground">
                            <Clock className="size-3.5" aria-hidden="true" />
                            {phase.duration}
                          </span>
                        ) : null}
                      </div>
                      {phase.description ? (
                        <p className="mt-2 text-sm text-muted-foreground">{phase.description}</p>
                      ) : null}
                    </CardHeader>
                    <CardBody className="space-y-4">
                      <div className="space-y-2">
                        {phase.milestones.map((milestone) => (
                          <button
                            key={milestone.id}
                            type="button"
                            disabled={togglingId === milestone.id}
                            onClick={() =>
                              void handleToggleMilestone(milestone.id, milestone.completed)
                            }
                            className={cn(
                              "flex w-full items-center gap-3 rounded-lg border p-3 text-left text-sm transition",
                              milestone.completed
                                ? "border-success/35 bg-success/[0.10] text-foreground"
                                : "border-border bg-muted/35 text-foreground hover:border-accent/50"
                            )}
                          >
                            {milestone.completed ? (
                              <CheckCircle2 className="size-5 shrink-0 text-success" aria-hidden="true" />
                            ) : (
                              <Circle className="size-5 shrink-0 text-muted-foreground" aria-hidden="true" />
                            )}
                            <span className={cn("flex-1", milestone.completed && "line-through opacity-80")}>
                              {milestone.title}
                            </span>
                            {milestone.skill_name ? (
                              <span className="rounded border border-border bg-panel px-2 py-0.5 text-xs text-muted-foreground">
                                {milestone.skill_name}
                              </span>
                            ) : null}
                          </button>
                        ))}
                      </div>

                      {phase.resources.length > 0 ? (
                        <div className="rounded-lg border border-border bg-muted/25 p-3">
                          <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                            <BookOpen className="size-3.5" aria-hidden="true" />
                            Recommended Resources
                          </div>
                          <ul className="list-disc space-y-1 pl-5 text-sm text-foreground">
                            {phase.resources.map((resource) => (
                              <li key={resource}>{resource}</li>
                            ))}
                          </ul>
                        </div>
                      ) : null}
                    </CardBody>
                  </Card>
                ))}
              </div>

              <div className="grid gap-6 lg:grid-cols-2">
                <Card>
                  <CardHeader>
                    <div className="flex items-center gap-2">
                      <FolderKanban className="size-5 text-warning" aria-hidden="true" />
                      <h3 className="font-semibold text-foreground">Practical Projects</h3>
                    </div>
                  </CardHeader>
                  <CardBody className="space-y-3">
                    {activeRoadmap.projects.map((project) => (
                      <div
                        key={project}
                        className="flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/35 p-3"
                      >
                        <span className="text-sm text-foreground">{project}</span>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => void handleTrackProject(project)}
                          icon={<Plus className="size-3.5" aria-hidden="true" />}
                        >
                          Track
                        </Button>
                      </div>
                    ))}
                  </CardBody>
                </Card>

                <Card>
                  <CardHeader>
                    <div className="flex items-center gap-2">
                      <ListChecks className="size-5 text-accent" aria-hidden="true" />
                      <h3 className="font-semibold text-foreground">Next Actions</h3>
                    </div>
                  </CardHeader>
                  <CardBody className="space-y-3">
                    {activeRoadmap.next_steps.map((action, index) => (
                      <div key={action} className="flex gap-3 text-sm text-foreground">
                        <span className="font-semibold text-accent">
                          {String(index + 1).padStart(2, "0")}
                        </span>
                        <span>{action}</span>
                      </div>
                    ))}
                  </CardBody>
                </Card>
              </div>
            </>
          ) : (
            <Card>
              <CardBody className="flex min-h-[24rem] items-center justify-center text-center">
                <div>
                  <div className="mx-auto grid size-12 place-items-center rounded-lg border border-accent/30 bg-accent/[0.12] text-accent">
                    <Sparkles className="size-6" aria-hidden="true" />
                  </div>
                  <h3 className="mt-4 font-semibold text-foreground">No structured roadmap yet</h3>
                  <p className="mx-auto mt-2 max-w-md text-sm text-muted-foreground">
                    Complete the 3-step Roadmap Builder on the left to generate skill gaps, learning phases, interactive milestones, and portfolio projects.
                  </p>
                </div>
              </CardBody>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
