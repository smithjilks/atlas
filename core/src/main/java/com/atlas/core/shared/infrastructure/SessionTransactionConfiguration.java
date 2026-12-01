package com.atlas.core.shared.infrastructure;

import org.jspecify.annotations.NullMarked;
import org.springframework.beans.factory.config.BeanPostProcessor;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.orm.jpa.AbstractEntityManagerFactoryBean;

@Configuration(proxyBeanMethods = false)
@NullMarked
class SessionTransactionConfiguration {

    /**
     * Gives the entity manager factory a dialect that scopes each transaction to the current
     * session. Set on the factory, not the transaction manager: the transaction manager copies its
     * dialect from the factory when it initialises, which would overwrite a customised one.
     */
    @Bean
    static BeanPostProcessor sessionAwareJpaDialect() {
        return new BeanPostProcessor() {
            @Override
            public Object postProcessBeforeInitialization(Object bean, String beanName) {
                if (bean instanceof AbstractEntityManagerFactoryBean factory) {
                    factory.setJpaDialect(new SessionAwareJpaDialect());
                }
                return bean;
            }
        };
    }
}
