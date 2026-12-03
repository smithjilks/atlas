package com.atlas.core.ai.web;

import com.atlas.core.ai.application.InstructionsNotFoundException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice
class AiExceptionHandler {

    @ExceptionHandler
    ProblemDetail notFound(InstructionsNotFoundException e) {
        var problem = ProblemDetail.forStatusAndDetail(HttpStatus.NOT_FOUND, e.getMessage());
        problem.setProperty("reason", "INSTRUCTIONS_NOT_FOUND");
        return problem;
    }
}
