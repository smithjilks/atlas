package com.atlas.core.ai.application;

/** The instructions the AI service adds to a workspace's prompts. */
public record ActiveInstructions(int version, String systemPrompt, String answerFormat) {}
