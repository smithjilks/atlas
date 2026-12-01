package com.atlas.core.shared.web;

import com.atlas.core.shared.NoTenantSelectedException;
import org.springframework.core.annotation.Order;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

/**
 * Errors any module can raise: bad input (IllegalArgumentException, 400 with the rule's message)
 * and a request that needs a tenant without one (403). Runs after the modules' own handlers.
 */
@RestControllerAdvice
@Order // lowest precedence
class ApiExceptionHandler {

    @ExceptionHandler
    ProblemDetail invalidInput(IllegalArgumentException e) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.BAD_REQUEST, e.getMessage());
    }

    @ExceptionHandler
    ProblemDetail noTenant(NoTenantSelectedException e) {
        var problem = ProblemDetail.forStatusAndDetail(HttpStatus.FORBIDDEN, e.getMessage());
        problem.setProperty("reason", "NO_TENANT");
        return problem;
    }
}
