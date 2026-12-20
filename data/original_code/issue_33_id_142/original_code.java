static boolean containSelf(List<ServiceInstance> serviceInstances, ServiceInstance selfInstance) {
    final String selfServiceName = selfInstance.getServiceName();
    final URI selfUri = selfInstance.getUri();
    final String cluster = selfInstance.getCluster();
    for (ServiceInstance serviceInstance : serviceInstances) {
      if (Objects.equals(selfServiceName, serviceInstance.getServiceName())) {
        if (Objects.equals(selfUri, serviceInstance.getUri())) {
          if (Objects.equals(cluster, serviceInstance.getCluster())) {
            return true;
          }
        }
      }
    }
    return false;
  }