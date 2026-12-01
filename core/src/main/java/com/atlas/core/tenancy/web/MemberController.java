package com.atlas.core.tenancy.web;

import com.atlas.core.tenancy.Role;
import com.atlas.core.tenancy.application.Member;
import com.atlas.core.tenancy.application.MemberService;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/** Members of the current tenant. Permissions are enforced in {@link MemberService}. */
@RestController
@RequestMapping("/api/members")
class MemberController {

    private final MemberService members;

    MemberController(MemberService members) {
        this.members = members;
    }

    @GetMapping
    List<Member> list() {
        return members.members();
    }

    @PatchMapping("/{userId}")
    Member changeRole(@PathVariable UUID userId, @Valid @RequestBody ChangeRoleRequest request) {
        return members.changeRole(userId, request.role());
    }

    @DeleteMapping("/{userId}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    void remove(@PathVariable UUID userId) {
        members.remove(userId);
    }

    /** Leave the current tenant. The token stops working for it on the next request. */
    @DeleteMapping("/me")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    void leave() {
        members.leave();
    }

    record ChangeRoleRequest(@NotNull Role role) {}
}
