package com.atlas.core.conversations.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Instant;
import java.util.UUID;
import org.junit.jupiter.api.Test;

class ConversationTests {

    @Test
    void theTitleIsTheFirstQuestionsFirstLine() {
        assertThat(Conversation.titleFrom("  How much   leave?\nMore detail here"))
                .isEqualTo("How much leave?");
    }

    @Test
    void longTitlesAreCutAtAWord() {
        var question = "What is the policy for " + "travel expenses ".repeat(10);

        var title = Conversation.titleFrom(question);

        assertThat(title)
                .hasSizeLessThanOrEqualTo(Conversation.MAX_TITLE_LENGTH)
                .endsWith("…");
        assertThat(title).doesNotContain("expens…");
    }

    @Test
    void anEmptyQuestionGetsAPlaceholderTitle() {
        assertThat(Conversation.titleFrom("   ")).isEqualTo("New conversation");
    }

    @Test
    void questionsMustHaveText() {
        var conversation = Conversation.start(UUID.randomUUID(), UUID.randomUUID(), "q", Instant.now());

        assertThatThrownBy(() -> Message.question(conversation, " ", Instant.now()))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> Message.answer(conversation, "", "[]", null, null, Instant.now()))
                .isInstanceOf(IllegalArgumentException.class);
    }
}
