public void run() {
                        boolean release = circularityLock.acquire();
                        try {
                            RedefinitionStrategy.Collector collector = redefinitionStrategy.make(poolStrategy,
                                    locationStrategy,
                                    descriptionStrategy,
                                    fallbackStrategy,
                                    listener,
                                    matcher,
                                    circularityLock);
                            Iterator<Map.Entry<StorageKey, Set<String>>> entries = types.entrySet().iterator();
                            while (entries.hasNext()) {
                                if (Thread.interrupted()) {
                                    return;
                                }
                                Map.Entry<StorageKey, Set<String>> entry = entries.next();
                                ClassLoader classLoader = entry.getKey().get();
                                if (classLoader != null || entry.getKey().isBootstrapLoader()) {
                                    Iterator<String> iterator = entry.getValue().iterator();
                                    while (iterator.hasNext()) {
                                        if (Thread.interrupted()) {
                                            return;
                                        }
                                        try {
                                            Class<?> type = Class.forName(iterator.next(), false, classLoader);
                                            collector.consider(type, !type.isArray()
                                                    && !type.isPrimitive()
                                                    && (DISPATCHER.isModifiableClass(instrumentation, type)
                                                    || ClassFileVersion.ofThisVm(ClassFileVersion.JAVA_V5).isAtMost(ClassFileVersion.JAVA_V5)));
                                        } catch (Throwable ignored) {
                                            /* do nothing */
                                        } finally {
                                            iterator.remove();
                                        }
                                    }
                                } else {
                                    entries.remove();
                                }
                            }
                            collector.apply(instrumentation,
                                    redefinitionBatchAllocator,
                                    redefinitionBatchListener,
                                    BatchAllocator.FIRST_BATCH);
                        } finally {
                            if (release) {
                                circularityLock.release();
                            }
                        }
                    }