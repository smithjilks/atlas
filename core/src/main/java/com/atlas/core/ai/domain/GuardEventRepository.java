package com.atlas.core.ai.domain;

import java.util.List;

public interface GuardEventRepository {

    GuardEvent save(GuardEvent event);

    /** The current workspace's newest events (row-level security picks the workspace). */
    List<GuardEvent> recent(int limit);
}
