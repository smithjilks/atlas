package com.atlas.core.conversations.web;

import com.atlas.core.conversations.application.ConversationNotFoundException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice
class ConversationsExceptionHandler {

    @ExceptionHandler
    ProblemDetail notFound(ConversationNotFoundException e) {
        var problem = ProblemDetail.forStatusAndDetail(HttpStatus.NOT_FOUND, e.getMessage());
        problem.setProperty("reason", "CONVERSATION_NOT_FOUND");
        return problem;
    }
}
