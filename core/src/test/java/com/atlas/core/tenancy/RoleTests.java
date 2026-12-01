package com.atlas.core.tenancy;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

/** The permission matrix agreed for Atlas: who may manage people, documents and the tenant. */
class RoleTests {

    @Test
    void adminsCanDoEverything() {
        assertThat(Role.ADMIN.permissions()).containsExactlyInAnyOrder(Permission.values());
    }

    @Test
    void editorsManageDocumentsButNotPeople() {
        assertThat(Role.EDITOR.allows(Permission.DOCUMENTS_WRITE)).isTrue();
        assertThat(Role.EDITOR.allows(Permission.MEMBERS_MANAGE)).isFalse();
        assertThat(Role.EDITOR.allows(Permission.TENANT_MANAGE)).isFalse();
    }

    @Test
    void membersAskAndRead() {
        assertThat(Role.MEMBER.permissions()).containsExactlyInAnyOrder(Permission.ASK, Permission.DOCUMENTS_READ);
    }
}
